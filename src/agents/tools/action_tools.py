import json
from datetime import date

from langchain_core.tools import BaseTool, tool
from sqlalchemy import or_, select

from src.config import get_settings
from src.db.base import AsyncSessionLocal
from src.db.models import (
    ActionSource,
    ApprovalStatus,
    AuditLog,
    Budget,
    Category,
    ClassificationStatus,
    Goal,
    OverallBudget,
    TxType,
)
from src.services.analytics import category_spent_range
from src.services.categorization import suggest_category_for_transaction
from src.services.goal_feasibility import build_feasibility_warning, check_goal_feasibility
from src.services.notifications import (
    evaluate_budget_notification,
    evaluate_goal_notification,
    evaluate_overall_budget_notification,
)
from src.services.period import period_bounds


def build_action_tools(user_id: int) -> list[BaseTool]:
    """Tools that PROPOSE a write instead of performing it directly.

    Each proposal is stored as a pending AuditLog row (approval=pending,
    source=ai_agent) with a JSON action_payload describing the write to apply.
    Nothing is actually changed until a human approves it via the
    /api/v1/proposals/{id}/approve endpoint — the agent must never claim the
    change has already taken effect.
    """

    @tool(response_format="content_and_artifact")
    async def create_or_update_budget(
        period: str, new_limit_amount: int, reason: str, category_name: str = ""
    ) -> tuple[str, dict]:
        """Tạo hoặc cập nhật NGAY hạn mức ngân sách — không qua HITL, khác với
        propose_create_transaction/propose_create_goal. Ngân sách chỉ là một hạn mức/mục
        tiêu theo dõi, không di chuyển tiền hay ghi giao dịch nào, nên áp dụng ngay thay vì
        bắt người dùng phê duyệt thêm một lần nữa — vẫn ghi lại đầy đủ trong nhật ký audit
        để xem lại sau nếu cần. Hiển thị luôn một thẻ ngân sách trong khung chat làm bằng
        chứng đã áp dụng.

        Để trống `category_name` khi người dùng muốn giới hạn TỔNG chi tiêu cả tháng (ví dụ
        "đặt ngân sách tổng 10 triệu/tháng"). Điền tên danh mục khi người dùng muốn giới hạn
        MỘT danh mục cụ thể (ăn uống, di chuyển...).

        Args:
            period: Tháng áp dụng, định dạng "YYYY-MM".
            new_limit_amount: Hạn mức mới (VND nguyên, dương).
            reason: Lý do, giải thích ngắn gọn cho người dùng.
            category_name: Tên danh mục chi tiêu (ví dụ: "Ăn uống"). Để trống ("") nếu là
                ngân sách tổng, không theo danh mục cụ thể nào.
        """
        async with AsyncSessionLocal() as session:
            category = None
            if category_name:
                # Matched in Python, not SQL: SQLite's LOWER() is ASCII-only and mangles
                # Vietnamese diacritics (e.g. "Ăn uống"), so a SQL-side case-insensitive
                # compare would silently miss real categories. Includes this user's
                # personal categories, not just global ones.
                chi_categories = (
                    await session.scalars(
                        select(Category).where(
                            Category.type == TxType.chi, or_(Category.user_id.is_(None), Category.user_id == user_id)
                        )
                    )
                ).all()
                category = next((c for c in chi_categories if c.name.lower() == category_name.lower()), None)
                if category is None:
                    return f"Không tìm thấy danh mục chi tiêu '{category_name}'. Không thể cập nhật ngân sách.", {}

            if category is not None:
                existing = await session.scalar(
                    select(Budget).where(
                        Budget.user_id == user_id, Budget.category_id == category.id, Budget.period == period
                    )
                )
            else:
                existing = await session.scalar(
                    select(OverallBudget).where(OverallBudget.user_id == user_id, OverallBudget.period == period)
                )
            old_display = f"{existing.limit_amount:,}đ" if existing else "Không giới hạn"
            new_display = f"{new_limit_amount:,}đ"

            if existing is not None:
                existing.limit_amount = new_limit_amount
            elif category is not None:
                session.add(Budget(user_id=user_id, category_id=category.id, period=period, limit_amount=new_limit_amount))
            else:
                session.add(OverallBudget(user_id=user_id, period=period, limit_amount=new_limit_amount))

            if category is not None:
                session.add(
                    AuditLog(
                        user_id=user_id,
                        action="Cập nhật ngân sách",
                        old_value=old_display,
                        new_value=new_display,
                        source=ActionSource.ai_agent,
                        approval=ApprovalStatus.approved,
                        result="success",
                        action_payload=json.dumps(
                            {
                                "type": "update_budget",
                                "category_id": category.id,
                                "period": period,
                                "new_limit_amount": new_limit_amount,
                                "reason": reason,
                            }
                        ),
                    )
                )
            else:
                session.add(
                    AuditLog(
                        user_id=user_id,
                        action="Cập nhật ngân sách tổng",
                        old_value=old_display,
                        new_value=new_display,
                        source=ActionSource.ai_agent,
                        approval=ApprovalStatus.approved,
                        result="success",
                        action_payload=json.dumps(
                            {"type": "update_overall_budget", "period": period, "new_limit_amount": new_limit_amount, "reason": reason}
                        ),
                    )
                )
            await session.commit()

            start, end = period_bounds(period)
            if category is not None:
                spent = await category_spent_range(session, user_id, category.id, start, end)
                await evaluate_budget_notification(session, user_id, category.id, period)
            else:
                spent = await category_spent_range(session, user_id, None, start, end)
                await evaluate_overall_budget_notification(session, user_id, period)

        remaining = new_limit_amount - spent
        if category is not None:
            artifact = {
                "category": category.name,
                "icon": category.icon,
                "color": category.color,
                "period": period,
                "spent": spent,
                "limit": new_limit_amount,
                "remaining": remaining,
                "days_left": max(0, (end - date.today()).days),
            }
            content = (
                f"Đã cập nhật ngân sách {category.name} tháng {period} từ {old_display} thành {new_display}. "
                f"Lý do: {reason}. Đã chi {spent:,}đ, còn lại {remaining:,}đ."
            )
        else:
            artifact = {
                "category": "Ngân sách tổng",
                "icon": "💰",
                "color": "#10b981",
                "period": period,
                "spent": spent,
                "limit": new_limit_amount,
                "remaining": remaining,
                "days_left": max(0, (end - date.today()).days),
            }
            content = (
                f"Đã cập nhật ngân sách tổng tháng {period} từ {old_display} thành {new_display}. "
                f"Lý do: {reason}. Đã chi {spent:,}đ, còn lại {remaining:,}đ."
            )
        return content, artifact

    @tool
    async def propose_create_goal(name: str, target_amount: int, deadline: str = "", icon: str = "🎯") -> str:
        """Đề xuất tạo một mục tiêu tiết kiệm mới cho người dùng.

        KHÔNG tạo mục tiêu ngay — chỉ tạo một đề xuất đang chờ người dùng phê duyệt
        trong giao diện chat. Luôn nói rõ với người dùng rằng đây là đề xuất chờ duyệt,
        không phải mục tiêu đã được tạo.

        BẮT BUỘC: nếu người dùng CHƯA tự nói rõ hạn hoàn thành (ngày/tháng cụ thể) và cũng
        chưa nói là không cần hạn, TUYỆT ĐỐI KHÔNG gọi công cụ này ngay — phải gọi
        `request_user_input` (input_type="date") trước để hỏi hạn qua lịch chọn ngày, rồi
        DỪNG LẠI chờ câu trả lời ở lượt sau. Chỉ gọi `propose_create_goal` với deadline rỗng
        khi người dùng đã chủ động xác nhận là không cần hạn.

        LƯU Ý: "hỏi hạn" ở trên LUÔN LUÔN nghĩa là gọi tool `request_user_input`, KHÔNG BAO GIỜ
        là tự viết một câu hỏi bằng chữ trong phần trả lời (ví dụ "Bạn muốn hoàn thành vào ngày
        nào?") rồi dừng lại — làm vậy vẫn SAI dù nội dung câu hỏi đúng, vì người dùng sẽ không có
        lịch chọn ngày để bấm. Nếu câu trả lời của bạn sắp chứa một câu hỏi về ngày/hạn, đó chính
        là dấu hiệu phải gọi `request_user_input` ngay lượt này thay vì viết câu hỏi đó ra.

        Nếu người dùng nói hạn theo KHOẢNG THỜI GIAN thay vì ngày cụ thể (ví dụ "tiết kiệm
        trong 6 tháng", "trong 2 tuần nữa"), TỰ TÍNH `deadline` = ngày hệ thống hiện tại
        (trong system prompt) cộng thêm đúng khoảng đó rồi gọi thẳng công cụ này — không cần
        hỏi lại qua `request_user_input` trong trường hợp đó, vì người dùng đã nói rõ đủ.

        Công cụ tự kiểm tra tính khả thi (theo nhịp để dành trung bình thật VÀ theo tổng số
        dư ví so với mọi mục tiêu đang có) trước khi tạo đề xuất — nếu không khả thi, câu trả
        lời trả về sẽ nói rõ lý do; PHẢI đọc và hỏi lại người dùng có muốn giữ nguyên không,
        không tự ý sửa lại số tiền/hạn thay người dùng.

        Args:
            name: Tên mục tiêu tiết kiệm (ví dụ: "Mua xe máy").
            target_amount: Số tiền mục tiêu cần đạt được (VND nguyên, dương).
            deadline: Hạn hoàn thành, định dạng "YYYY-MM-DD". Để trống nếu không có hạn.
            icon: Emoji đại diện cho mục tiêu (mặc định "🎯").
        """
        if target_amount <= 0:
            return "Số tiền mục tiêu phải lớn hơn 0. Không thể tạo đề xuất."

        parsed_deadline: date | None = None
        if deadline:
            try:
                parsed_deadline = date.fromisoformat(deadline)
            except ValueError:
                return f"Định dạng ngày '{deadline}' không hợp lệ. Vui lòng dùng định dạng YYYY-MM-DD."

        deadline_display = parsed_deadline.isoformat() if parsed_deadline else "không có hạn"

        async with AsyncSessionLocal() as session:
            proposal = AuditLog(
                user_id=user_id,
                action="Tạo mục tiêu tiết kiệm",
                old_value=None,
                new_value=f"{name}: {target_amount:,}đ, hạn {deadline_display}",
                source=ActionSource.ai_agent,
                approval=ApprovalStatus.pending,
                result="pending",
                action_payload=json.dumps(
                    {
                        "type": "create_goal",
                        "name": name,
                        "target_amount": target_amount,
                        "deadline": parsed_deadline.isoformat() if parsed_deadline else None,
                        "icon": icon,
                    }
                ),
            )
            session.add(proposal)
            await session.commit()
            await session.refresh(proposal)

            feasibility = await check_goal_feasibility(session, user_id, target_amount, 0, parsed_deadline)

        warning_text = build_feasibility_warning(feasibility)
        warning = f" ⚠️ CẢNH BÁO CHƯA CHẮC KHẢ THI: {warning_text}. Bạn vẫn muốn giữ nguyên chứ?" if warning_text else ""

        return (
            f"Đã tạo đề xuất #{proposal.id}: tạo mục tiêu tiết kiệm '{name}' với số tiền mục tiêu "
            f"{target_amount:,}đ, hạn {deadline_display}. Đề xuất đang chờ bạn phê duyệt trong khung chat — "
            "chưa có gì được tạo." + warning
        )

    @tool(response_format="content_and_artifact")
    async def contribute_to_goal(goal_name: str, amount: int) -> tuple[str, dict]:
        """Ghi nhận NGAY việc người dùng để dành thêm tiền vào một mục tiêu tiết kiệm đã có
        — không qua HITL, giống `create_or_update_budget`: đây chỉ là con số theo dõi tiến độ,
        KHÔNG di chuyển tiền hay tạo giao dịch thật nào, nên áp dụng ngay thay vì bắt người
        dùng phê duyệt thêm. Dùng khi người dùng nói kiểu "tôi vừa để dành 2 triệu cho mục
        tiêu mua xe", "góp thêm 500k vào quỹ du lịch".

        LƯU Ý: vì không phải tiền di chuyển thật, số dư VÍ không đổi — nhưng "số dư khả dụng"
        (số tiền thật sự tự do để chi, đã trừ phần còn thiếu của các mục tiêu có hạn) sẽ TĂNG
        lên đúng bằng số tiền vừa góp, vì phần còn thiếu của mục tiêu đó giảm đi. Nói rõ điều
        này khi trả lời nếu mục tiêu có hạn hoàn thành.

        Args:
            goal_name: Tên mục tiêu tiết kiệm cần góp thêm tiền (ví dụ "Mua xe máy").
            amount: Số tiền góp thêm (VND nguyên, dương).
        """
        if amount <= 0:
            return "Số tiền góp thêm phải lớn hơn 0.", {}

        async with AsyncSessionLocal() as session:
            goals = (await session.scalars(select(Goal).where(Goal.user_id == user_id))).all()
            goal = next((g for g in goals if g.name.lower() == goal_name.lower()), None)
            if goal is None:
                return f"Không tìm thấy mục tiêu tiết kiệm '{goal_name}'.", {}

            old_saved = goal.saved_amount
            goal.saved_amount += amount
            await session.commit()
            await evaluate_goal_notification(session, user_id, goal.id)

            remaining_note = ""
            if goal.deadline is not None:
                remaining_note = (
                    f" Số dư khả dụng của bạn vừa tăng thêm {amount:,}đ vì phần còn thiếu của mục tiêu này giảm."
                )

            all_goals = (await session.scalars(select(Goal).where(Goal.user_id == user_id))).all()
            points = [
                {"label": g.name, "value": g.saved_amount, "target": g.target_amount}
                for g in sorted(all_goals, key=lambda g: g.saved_amount / g.target_amount if g.target_amount else 0)
            ]

        pct = round(goal.saved_amount / goal.target_amount * 100) if goal.target_amount else 0
        content = (
            f"Đã góp thêm {amount:,}đ vào mục tiêu '{goal.name}' — từ {old_saved:,}đ lên {goal.saved_amount:,}đ "
            f"({pct}% mục tiêu {goal.target_amount:,}đ)." + remaining_note
        )
        return content, {"chart_type": "bar", "title": "Tiến độ mục tiêu tiết kiệm", "data": points}

    @tool
    async def propose_create_transaction(
        tx_date: str, description: str, tx_type: str, amount: int, category_name: str = "", note: str = "",
        is_cash: bool = False,
    ) -> str:
        """Đề xuất ghi nhận một giao dịch thu/chi mới mà người dùng vừa mô tả bằng lời — ví dụ
        "tôi vừa chi 50k ăn trưa", "hôm qua nhận lương 15 triệu". Đây là cách chính để người
        dùng nhập giao dịch bằng ngôn ngữ tự nhiên, PHẢI dùng công cụ này ngay khi người dùng
        mô tả một khoản thu/chi cụ thể — không được bảo họ tự vào form nhập tay.

        KHÔNG ghi giao dịch ngay — chỉ tạo một đề xuất đang chờ người dùng phê duyệt trong
        giao diện chat, giống các đề xuất khác. Luôn nói rõ với người dùng đây là đề xuất chờ
        duyệt, không phải giao dịch đã được ghi nhận.

        Args:
            tx_date: Ngày giao dịch, định dạng "YYYY-MM-DD". Người dùng không nói rõ ngày thì
                dùng ngày hôm nay.
            description: Mô tả ngắn gọn giao dịch (ví dụ "Ăn trưa", "Lương tháng 8").
            tx_type: "chi" cho khoản chi tiêu, "thu" cho khoản thu nhập.
            amount: Số tiền giao dịch (VND nguyên, LUÔN dương — hệ thống tự áp dấu theo
                tx_type, không tự trừ dấu âm cho khoản chi).
            category_name: Tên danh mục phù hợp nhất với loại giao dịch (ví dụ "Ăn uống" cho
                chi, "Lương" cho thu). Để trống nếu không rõ danh mục nào phù hợp — hệ thống
                sẽ tự động gợi ý danh mục dựa trên mô tả giao dịch.
            note: Ghi chú thêm nếu người dùng có nhắc tới, để trống nếu không có.
            is_cash: True CHỈ KHI người dùng chủ động nói rõ đây là tiền mặt (ví dụ "trả tiền
                mặt", "tiền mặt", "rút tiền mặt ra trả"). KHÔNG tự suy đoán khi không có tín
                hiệu rõ ràng — mặc định False, đừng hỏi lại người dùng chỉ để xác định trường
                này, để trống/False là hoàn toàn bình thường.
        """
        if tx_type not in ("chi", "thu"):
            return f"Loại giao dịch '{tx_type}' không hợp lệ. Phải là 'chi' hoặc 'thu'."
        if amount <= 0:
            return "Số tiền giao dịch phải lớn hơn 0. Không thể tạo đề xuất."
        try:
            parsed_date = date.fromisoformat(tx_date)
        except ValueError:
            return f"Định dạng ngày '{tx_date}' không hợp lệ. Vui lòng dùng định dạng YYYY-MM-DD."

        # The sign is derived here from tx_type, never taken from the model — so a
        # miscounted expense can't silently land as income (or vice versa).
        signed_amount = amount if tx_type == "thu" else -amount

        async with AsyncSessionLocal() as session:
            # Matched in Python for the same reason as create_or_update_budget: SQLite's
            # LOWER() is ASCII-only and mangles Vietnamese diacritics.
            same_type_categories = (
                await session.scalars(
                    select(Category).where(
                        Category.type == TxType(tx_type),
                        or_(Category.user_id.is_(None), Category.user_id == user_id),
                    )
                )
            ).all()

            category_id: int | None = None
            category_display = "chưa phân loại"
            unmatched_name_note = ""
            classification_confidence: float | None = None
            classification_status = None
            if category_name:
                matched = next((c for c in same_type_categories if c.name.lower() == category_name.lower()), None)
                if matched:
                    category_id = matched.id
                    category_display = matched.name
                else:
                    unmatched_name_note = f" (không tìm thấy danh mục '{category_name}')"

            # No name given, or the model's name didn't match a real category — fall
            # back to the same AI classifier used for CSV import / bank sync, instead
            # of leaving the proposal uncategorized.
            merchant: str | None = None
            if category_id is None:
                suggestion = await suggest_category_for_transaction(
                    description, TxType(tx_type), list(same_type_categories)
                )
                merchant = suggestion.merchant
                if suggestion.category_id is not None:
                    settings = get_settings()
                    classification_confidence = suggestion.confidence
                    if suggestion.confidence >= settings.classification_confidence_threshold:
                        category_id = suggestion.category_id
                        classification_status = ClassificationStatus.classified
                        suggested_category = next(c for c in same_type_categories if c.id == suggestion.category_id)
                        category_display = f"{suggested_category.name} (AI gợi ý, {suggestion.confidence:.0%})"
                    else:
                        classification_status = ClassificationStatus.needs_review

            proposal = AuditLog(
                user_id=user_id,
                action="Ghi nhận giao dịch",
                old_value=None,
                new_value=f"{description}: {signed_amount:+,}đ ({parsed_date.isoformat()}) — {category_display}",
                source=ActionSource.ai_agent,
                approval=ApprovalStatus.pending,
                result="pending",
                action_payload=json.dumps(
                    {
                        "type": "create_transaction",
                        "tx_date": parsed_date.isoformat(),
                        "description": description,
                        "tx_type": tx_type,
                        "amount": signed_amount,
                        "category_id": category_id,
                        "note": note or None,
                        "classification_confidence": classification_confidence,
                        "classification_status": classification_status.value if classification_status else None,
                        "merchant": merchant,
                        "is_cash": is_cash,
                    }
                ),
            )
            session.add(proposal)
            await session.commit()
            await session.refresh(proposal)

        return (
            f"Đã tạo đề xuất #{proposal.id}: ghi nhận giao dịch {tx_type} '{description}' "
            f"{amount:,}đ ngày {parsed_date.isoformat()}{unmatched_name_note}, danh mục {category_display}. "
            "Đề xuất đang chờ bạn phê duyệt trong khung chat — chưa có gì được ghi nhận."
        )

    @tool
    async def propose_create_category(name: str, tx_type: str, icon: str = "📦") -> str:
        """Đề xuất tạo MỘT danh mục cá nhân mới — dùng khi không có danh mục nào có sẵn
        (chung hoặc riêng của người dùng) phù hợp với một khoản thu/chi mà người dùng vừa
        mô tả, và người dùng đồng ý tạo danh mục mới thay vì chọn một danh mục có sẵn.

        KHÔNG tạo ngay — chỉ tạo một đề xuất đang chờ người dùng phê duyệt trong giao
        diện chat. Danh mục này là RIÊNG của người dùng hiện tại (không hiển thị cho
        người dùng khác) — khác với danh mục chung do admin quản lý.

        LƯU Ý: đề xuất giao dịch/chuyển khoản liên quan (nếu có) nên được tạo NGAY SAU
        đề xuất này trong cùng lượt trả lời — nhưng vì danh mục mới chưa thực sự tồn tại
        cho đến khi được phê duyệt, giao dịch đó sẽ tạm thời chưa phân loại được; hãy nói
        rõ với người dùng là họ có thể tự sửa lại danh mục cho giao dịch sau khi phê
        duyệt đề xuất danh mục mới.

        Args:
            name: Tên danh mục mới (ví dụ "Trả nợ/mượn bạn bè", "Học phí").
            tx_type: "chi" cho danh mục chi tiêu, "thu" cho danh mục thu nhập.
            icon: Một emoji đại diện phù hợp, để mặc định "📦" nếu không chắc.
        """
        if tx_type not in ("chi", "thu"):
            return f"Loại danh mục '{tx_type}' không hợp lệ. Phải là 'chi' hoặc 'thu'."
        if not name.strip():
            return "Cần tên danh mục để tạo đề xuất."

        async with AsyncSessionLocal() as session:
            same_type_categories = (
                await session.scalars(
                    select(Category).where(
                        Category.type == TxType(tx_type),
                        or_(Category.user_id.is_(None), Category.user_id == user_id),
                    )
                )
            ).all()
            if any(c.name.lower() == name.lower() for c in same_type_categories):
                return f"Danh mục '{name}' đã tồn tại (chung hoặc riêng của bạn) — không cần tạo mới."

            proposal = AuditLog(
                user_id=user_id,
                action="Tạo danh mục mới",
                old_value=None,
                new_value=f"{icon} {name} ({tx_type})",
                source=ActionSource.ai_agent,
                approval=ApprovalStatus.pending,
                result="pending",
                action_payload=json.dumps({"type": "create_category", "name": name, "tx_type": tx_type, "icon": icon}),
            )
            session.add(proposal)
            await session.commit()
            await session.refresh(proposal)

        return (
            f"Đã tạo đề xuất #{proposal.id}: tạo danh mục riêng '{name}' ({tx_type}). "
            "Đề xuất đang chờ bạn phê duyệt trong khung chat — chưa có gì được tạo."
        )

    return [
        create_or_update_budget,
        propose_create_goal,
        contribute_to_goal,
        propose_create_transaction,
        propose_create_category,
    ]
