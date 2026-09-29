from datetime import date, timedelta

from langchain_core.tools import BaseTool, tool
from sqlalchemy import or_, select

from src.db.base import AsyncSessionLocal
from src.db.models import Budget, Category, Goal, Transaction, TxType
from src.services.analytics import (
    REAL_MONEY_FILTERS,
    category_spent_range,
    income_expense_totals,
    income_expense_totals_range,
    net_chi_rows,
    spending_by_category,
)
from src.services.period import period_bounds


@tool
def request_user_input(input_type: str, prompt: str, options: list[str] | None = None) -> str:
    """Yêu cầu người dùng cung cấp thông tin qua một giao diện tương tác thật trong khung
    chat (lịch chọn ngày, danh sách lựa chọn dạng nút bấm, ô nhập số tiền, hoặc nút xác
    nhận có/không) — thay vì hỏi bằng văn bản tự do rồi tự đoán câu trả lời.

    Dùng công cụ này khi cần người dùng cung cấp:
    - Một ngày cụ thể (input_type="date", ví dụ hạn hoàn thành mục tiêu tiết kiệm).
    - Chọn 1 trong nhiều lựa chọn liệt kê sẵn (input_type="choice", PHẢI kèm options).
    - Một số tiền (input_type="amount").
    - Xác nhận có/không cho một hành động (input_type="confirm").

    Đây là MỘT công cụ dùng cho cả 4 kiểu nhập liệu — không gọi công cụ khác để hỏi ngày/lựa
    chọn/số tiền/xác nhận. Sau khi gọi, hãy DỪNG LẠI và chờ người dùng trả lời qua giao diện ở
    lượt tiếp theo — KHÔNG tự đoán câu trả lời thay người dùng.

    Args:
        input_type: "date", "choice", "amount", hoặc "confirm".
        prompt: Câu hỏi ngắn gọn hiển thị cho người dùng
            (ví dụ: "Bạn muốn hoàn thành mục tiêu vào ngày nào?").
        options: Danh sách lựa chọn hiển thị dạng nút bấm — CHỈ dùng khi input_type="choice"
            (ví dụ: ["Ăn uống", "Giải trí", "Mua sắm"]). Bỏ trống với các input_type khác.
    """
    if input_type not in ("date", "choice", "amount", "confirm"):
        return f"input_type '{input_type}' không hợp lệ. Dùng 'date', 'choice', 'amount', hoặc 'confirm'."
    return "Đã hiển thị giao diện nhập liệu cho người dùng trong khung chat."


@tool
def suggest_replies(suggestions: list[str]) -> str:
    """Gợi ý 2-4 câu tiếp theo ngắn gọn, đúng ngữ cảnh nội dung vừa trao đổi, hiển thị dưới
    dạng nút bấm để người dùng chọn nhanh thay vì phải tự gõ — ví dụ sau khi trả lời về ngân
    sách một danh mục, gợi ý 'Nhắc khi gần hết ngân sách', 'Thêm ngân sách mục khác'.

    Chỉ gọi công cụ này khi có gợi ý THẬT SỰ liên quan trực tiếp tới nội dung vừa trả lời —
    không gọi cho lời chào chung chung, và không bịa gợi ý không liên quan tới cuộc trò chuyện.
    Mỗi gợi ý PHẢI là một câu người dùng có thể bấm để gửi thẳng làm tin nhắn tiếp theo (viết
    ở ngôi thứ nhất, ngắn gọn, tối đa khoảng 6 từ nếu có thể).

    Args:
        suggestions: Danh sách 2-4 gợi ý ngắn gọn.
    """
    return "Đã hiển thị các gợi ý tiếp theo cho người dùng."


def _shift_period(period: str, delta_months: int) -> str:
    """'2025-08' shifted by -2 -> '2025-06'."""
    year, month = (int(p) for p in period.split("-"))
    index = year * 12 + (month - 1) + delta_months
    year, month = index // 12, index % 12 + 1
    return f"{year:04d}-{month:02d}"


def build_chart_tools(user_id: int) -> list[BaseTool]:
    """Tools that render a real chart in the chat UI instead of a text description.

    Split into one narrowly-named tool per chart shape (rather than one `request_chart`
    tool with a `chart_type` string the model had to pick correctly from prose rules) —
    tool-calling models are more reliable at choosing the right *tool* from a list of
    clearly-named options than at choosing the right *parameter value* buried inside a
    single do-everything tool, and each tool's own docstring only has to describe its
    own use case instead of disambiguating against four others in one long paragraph.

    The numbers (and category colors) are computed here from the DB, then stashed as
    the ToolMessage's `artifact` — the model never sees or restates them as its own
    content, so the chart the frontend draws can't drift from the model's wording.
    """

    @tool(response_format="content_and_artifact")
    async def chart_spending_by_category(period: str = "", months: int = 0) -> tuple[str, dict]:
        """Biểu đồ TRÒN: tỉ lệ chi tiêu theo TỪNG DANH MỤC trong một tháng (hoặc gộp nhiều
        tháng gần nhất). Dùng khi người dùng hỏi "chi tiêu theo danh mục", "chi vào đâu nhiều
        nhất", "tỉ lệ chi tiêu", "chi nhiều cho danh mục nào nhất" — mà KHÔNG nhắc tới một danh
        mục cụ thể nào. Widget hiển thị đủ danh sách từng danh mục kèm số tiền VÀ tổng cộng để
        người dùng tự đối chiếu — dùng công cụ này thay vì `get_spending_summary` bất cứ khi nào
        người dùng muốn XEM breakdown theo danh mục, không chỉ một câu trả lời bằng văn bản. Nếu
        người dùng chỉ muốn xem MỘT danh mục cụ thể qua thời gian, dùng `chart_category_over_time`
        thay vì công cụ này. Sau khi gọi, chỉ nhận xét ngắn gọn, không liệt kê lại số liệu.

        Args:
            period: Tháng "mốc" (kết thúc), định dạng "YYYY-MM". Để trống để tự dùng tháng
                gần nhất có giao dịch.
            months: Số tháng gộp lại tính đến `period` — mặc định 1 (chỉ một tháng). Ví dụ
                months=3 sẽ cộng dồn chi tiêu theo danh mục của 3 tháng gần nhất.
        """
        async with AsyncSessionLocal() as session:
            resolved_period = period
            if not resolved_period:
                latest_date = await session.scalar(
                    select(Transaction.tx_date)
                    .where(Transaction.user_id == user_id)
                    .order_by(Transaction.tx_date.desc())
                    .limit(1)
                )
                if not latest_date:
                    return "Người dùng chưa có giao dịch nào, không thể vẽ biểu đồ.", {}
                resolved_period = latest_date.strftime("%Y-%m")

            span = max(1, months)
            start_period = _shift_period(resolved_period, -(span - 1))
            breakdown = await spending_by_category(
                session, user_id, start_period, resolved_period if span > 1 else None
            )
            if not breakdown:
                return "Không có chi tiêu nào trong khoảng thời gian này để vẽ biểu đồ.", {}

            points = [{"label": name, "value": total, "color": color} for name, total, color in breakdown]
            summary = "; ".join(f"{p['label']}: {p['value']:,}đ" for p in points)
            period_label = resolved_period if span == 1 else f"{start_period} → {resolved_period}"
            content = f"Đã hiển thị biểu đồ chi tiêu theo danh mục ({period_label}). Số liệu: {summary}."
            return content, {
                "chart_type": "pie",
                "title": f"Chi tiêu theo danh mục — {period_label}",
                "data": points,
            }

    @tool(response_format="content_and_artifact")
    async def chart_income_vs_expense(months: int = 0) -> tuple[str, dict]:
        """Biểu đồ CỘT: tổng thu nhập vs tổng chi tiêu theo TỪNG THÁNG, nhiều tháng liên tiếp.
        Dùng cho câu hỏi so sánh/xu hướng thu chi TỔNG QUÁT theo tháng — kể cả khi người dùng
        chỉ nói "so sánh chi tiêu tháng này với tháng trước" (không nhắc thu nhập, months=2:
        biểu đồ tự hiện cả hai cột). CHỈ dùng khi KHÔNG nhắc tới một danh mục cụ thể nào — nếu
        có tên danh mục, dùng `chart_category_over_time` thay vì công cụ này. Sau khi gọi, chỉ
        nhận xét ngắn gọn, không liệt kê lại số liệu.

        Args:
            months: Số tháng hiển thị trên trục thời gian — mặc định 6, tối đa 24. Suy ra từ
                câu hỏi, ví dụ "so với tháng trước" → months=2, "quý này" → months=3.
        """
        async with AsyncSessionLocal() as session:
            span = min(max(months or 6, 2), 24)
            income_rows = (
                await session.execute(
                    select(Transaction.tx_date, Transaction.amount).where(
                        Transaction.user_id == user_id,
                        Transaction.type == TxType.thu,
                        Transaction.linked_transaction_id.is_(None),
                        *REAL_MONEY_FILTERS,
                    )
                )
            ).all()
            expense_rows = await net_chi_rows(session, user_id)
            if not income_rows and not expense_rows:
                return "Người dùng chưa có giao dịch nào, không thể vẽ biểu đồ.", {}

            buckets: dict[str, dict[str, int]] = {}
            for tx_date, amount in income_rows:
                key = tx_date.strftime("%Y-%m")
                buckets.setdefault(key, {"income": 0, "expense": 0})["income"] += amount
            for tx_date, net_amount in expense_rows:
                key = tx_date.strftime("%Y-%m")
                buckets.setdefault(key, {"income": 0, "expense": 0})["expense"] += net_amount

            recent_months = sorted(buckets)[-span:]
            points = [
                {"label": f"T{int(m.split('-')[1])}", "income": buckets[m]["income"], "expense": buckets[m]["expense"]}
                for m in recent_months
            ]
            summary = "; ".join(f"{p['label']}: thu {p['income']:,}đ, chi {p['expense']:,}đ" for p in points)
            content = f"Đã hiển thị biểu đồ thu nhập và chi tiêu {len(points)} tháng gần nhất. Số liệu: {summary}."
            return content, {
                "chart_type": "bar",
                "title": f"Thu nhập vs Chi tiêu — {len(points)} tháng gần nhất",
                "data": points,
            }

    @tool(response_format="content_and_artifact")
    async def chart_period_comparison(period: str = "", compare_period: str = "", category: str = "") -> tuple[str, dict]:
        """Biểu đồ CỘT: so sánh trực tiếp thu/chi giữa HAI mốc thời gian cụ thể (ví dụ "so sánh
        chi tiêu tháng này với tháng trước", "so sánh tháng 6 với tháng 7"). Dùng công cụ này
        thay vì `chart_income_vs_expense` khi người dùng chỉ so sánh đúng 2 tháng/kỳ, không phải
        xem xu hướng nhiều tháng liên tiếp. Sau khi gọi, chỉ nhận xét ngắn gọn, không liệt kê lại
        số liệu.

        Args:
            period: Tháng THỨ NHẤT cần so sánh, định dạng "YYYY-MM". BẮT BUỘC trích xuất và điền
                đúng tháng người dùng nêu ra — ví dụ "so sánh tháng 10 và tháng 7" → period=
                "2026-10" (suy ra năm từ thời gian hệ thống hiện tại trong system prompt nếu
                người dùng không nói rõ năm). "tháng này" → đúng tháng hiện tại theo thời gian hệ
                thống. CHỈ để trống khi người dùng KHÔNG nêu tháng cụ thể nào (khi đó mặc định
                dùng tháng hiện tại) — đừng để trống chỉ vì đã có compare_period.
            compare_period: Tháng THỨ HAI để đối chiếu, định dạng "YYYY-MM". BẮT BUỘC điền nếu
                người dùng nêu rõ tháng thứ hai — ví dụ "so sánh tháng 10 và tháng 7" →
                compare_period="2026-07". CHỈ để trống khi người dùng không nói rõ tháng thứ hai
                (ví dụ chỉ nói "tháng trước") — khi đó công cụ tự dùng tháng liền trước `period`.
            category: Để trống để so sánh TOÀN BỘ thu/chi giữa hai tháng, hoặc điền tên một danh
                mục chi tiêu để chỉ so sánh riêng danh mục đó (ví dụ "Ăn uống").
        """
        resolved_period = period or date.today().strftime("%Y-%m")
        resolved_compare = compare_period or _shift_period(resolved_period, -1)
        # Chronological order (older first) regardless of which one the caller passed as
        # `period` vs `compare_period` — reads left-to-right naturally.
        first, second = sorted([resolved_period, resolved_compare])

        def _label(p: str) -> str:
            year, month = p.split("-")
            return f"Tháng {int(month)}/{year}"

        async with AsyncSessionLocal() as session:
            if category:
                chi_categories = (
                    await session.scalars(
                        select(Category).where(
                            Category.type == TxType.chi,
                            or_(Category.user_id.is_(None), Category.user_id == user_id),
                        )
                    )
                ).all()
                cat = next((c for c in chi_categories if c.name.lower() == category.lower()), None)
                if cat is None:
                    return f"Không tìm thấy danh mục chi tiêu '{category}'.", {}

                points = []
                for p in (first, second):
                    start, end = period_bounds(p)
                    spent = await category_spent_range(session, user_id, cat.id, start, end)
                    points.append({"label": _label(p), "value": spent})
                summary = "; ".join(f"{pt['label']}: {pt['value']:,}đ" for pt in points)
                content = (
                    f"Đã hiển thị biểu đồ so sánh chi tiêu '{cat.name}' giữa {_label(first)} và "
                    f"{_label(second)}. Số liệu: {summary}."
                )
                return content, {
                    "chart_type": "bar",
                    "title": f"So sánh chi tiêu '{cat.name}' — {_label(first)} vs {_label(second)}",
                    "data": points,
                }

            points = []
            for p in (first, second):
                start, end = period_bounds(p)
                income, expense = await income_expense_totals_range(session, user_id, start, end)
                points.append({"label": _label(p), "income": income, "expense": expense})
            summary = "; ".join(f"{pt['label']}: thu {pt['income']:,}đ, chi {pt['expense']:,}đ" for pt in points)
            content = (
                f"Đã hiển thị biểu đồ so sánh thu/chi giữa {_label(first)} và {_label(second)}. "
                f"Số liệu: {summary}."
            )
            return content, {
                "chart_type": "bar",
                "title": f"So sánh thu/chi — {_label(first)} vs {_label(second)}",
                "data": points,
            }

    @tool(response_format="content_and_artifact")
    async def chart_goal_progress() -> tuple[str, dict]:
        """Biểu đồ CỘT: tiến độ từng MỤC TIÊU tiết kiệm (đã tiết kiệm vs còn thiếu). Dùng khi
        người dùng nói "theo mục tiêu", "tiến độ tiết kiệm", "so sánh các mục tiêu". Sau khi
        gọi, chỉ nhận xét ngắn gọn, không liệt kê lại số liệu."""
        async with AsyncSessionLocal() as session:
            goals = (await session.scalars(select(Goal).where(Goal.user_id == user_id))).all()
            if not goals:
                return "Người dùng chưa có mục tiêu tiết kiệm nào, không thể vẽ biểu đồ.", {}

            points = [
                {"label": g.name, "value": g.saved_amount, "target": g.target_amount}
                for g in sorted(goals, key=lambda g: g.saved_amount / g.target_amount if g.target_amount else 0)
            ]
            summary = "; ".join(f"{p['label']}: {p['value']:,}đ/{p['target']:,}đ" for p in points)
            content = f"Đã hiển thị biểu đồ tiến độ mục tiêu tiết kiệm. Số liệu: {summary}."
            return content, {
                "chart_type": "bar",
                "title": "Tiến độ mục tiêu tiết kiệm",
                "data": points,
            }

    @tool(response_format="content_and_artifact")
    async def chart_category_over_time(category: str, months: int = 0) -> tuple[str, dict]:
        """Biểu đồ ĐƯỜNG: XU HƯỚNG chi tiêu của MỘT danh mục cụ thể qua N THÁNG GẦN NHẤT tính từ
        giao dịch mới nhất — không nhận tháng cụ thể, chỉ nhận SỐ LƯỢNG tháng. Dùng khi câu hỏi
        nhắc tới một danh mục cụ thể mà KHÔNG nêu tên tháng nào (ví dụ "chi tiêu ăn uống mấy
        tháng qua thế nào", "xu hướng chi tiêu giải trí gần đây") — LUÔN ưu tiên công cụ này hơn
        `chart_income_vs_expense` trong trường hợp đó. NGƯỢC LẠI, nếu câu hỏi nêu rõ tên hai
        tháng cụ thể cho một danh mục (ví dụ "so sánh chi tiêu danh mục giải trí tháng 7 và
        tháng 8") — dùng `chart_period_comparison(category=...)` thay vì công cụ này, vì công cụ
        này không thể chọn đúng hai tháng cụ thể mà chỉ luôn lấy N tháng gần nhất có dữ liệu. Sau
        khi gọi, chỉ nhận xét ngắn gọn, không liệt kê lại số liệu.

        Args:
            category: Tên danh mục chi tiêu cần xem (ví dụ "Ăn uống", "Giải trí").
            months: Số tháng hiển thị trên trục thời gian — mặc định 6, tối đa 24. Suy ra từ
                câu hỏi, ví dụ "2 tháng 7 và 8" → months=2.
        """
        async with AsyncSessionLocal() as session:
            chi_categories = (
                await session.scalars(
                    select(Category).where(
                        Category.type == TxType.chi,
                        or_(Category.user_id.is_(None), Category.user_id == user_id),
                    )
                )
            ).all()
            # Matched in Python, not SQL — SQLite's LOWER() is ASCII-only and mangles
            # Vietnamese diacritics, same reasoning as elsewhere in this codebase.
            cat = next((c for c in chi_categories if c.name.lower() == category.lower()), None)
            if cat is None:
                return f"Không tìm thấy danh mục chi tiêu '{category}'.", {}

            span = min(max(months or 6, 2), 24)
            rows = await net_chi_rows(session, user_id, category_id=cat.id)
            if not rows:
                return f"Chưa có chi tiêu nào cho danh mục '{cat.name}'.", {}

            buckets: dict[str, int] = {}
            for tx_date, net_amount in rows:
                key = tx_date.strftime("%Y-%m")
                buckets[key] = buckets.get(key, 0) + net_amount

            recent_months = sorted(buckets)[-span:]
            points = [{"label": f"T{int(m.split('-')[1])}", "value": buckets[m]} for m in recent_months]
            summary = "; ".join(f"{p['label']}: {p['value']:,}đ" for p in points)
            content = f"Đã hiển thị biểu đồ xu hướng chi tiêu '{cat.name}' {len(points)} tháng gần nhất. Số liệu: {summary}."
            return content, {
                "chart_type": "line",
                "title": f"Xu hướng chi tiêu — {cat.name}",
                "data": points,
            }

    @tool(response_format="content_and_artifact")
    async def chart_spending_by_day(date_from: str, date_to: str) -> tuple[str, dict]:
        """Biểu đồ ĐƯỜNG: chi tiêu theo TỪNG NGÀY trong một khoảng ngày cụ thể (tối đa 62
        ngày). Dùng khi người dùng hỏi về một khoảng NGÀY, không phải tháng (ví dụ "chi tiêu từ
        ngày 1 đến 15", "tuần trước tôi chi thế nào", "3 ngày qua") — các công cụ biểu đồ khác
        chỉ tính theo tháng, không tính đúng theo ngày lẻ. Tự tính date_from/date_to từ THỜI
        GIAN HỆ THỐNG HIỆN TẠI trong system prompt, đừng hỏi lại người dùng ngày hôm nay. Sau
        khi gọi, chỉ nhận xét ngắn gọn, không liệt kê lại số liệu.

        Args:
            date_from: Ngày bắt đầu, định dạng "YYYY-MM-DD".
            date_to: Ngày kết thúc, định dạng "YYYY-MM-DD" (tối đa cách date_from 62 ngày).
        """
        try:
            start = date.fromisoformat(date_from)
            end = date.fromisoformat(date_to)
        except ValueError:
            return "date_from/date_to phải đúng định dạng YYYY-MM-DD.", {}
        if start > end:
            start, end = end, start
        if (end - start).days > 62:
            return (
                "Khoảng ngày quá dài để vẽ biểu đồ theo từng ngày (tối đa 62 ngày) — "
                "dùng chart_income_vs_expense hoặc chart_spending_by_category cho khoảng dài hơn.",
                {},
            )

        async with AsyncSessionLocal() as session:
            rows = await net_chi_rows(session, user_id, start=start, end=end)
        if not rows:
            return f"Không có chi tiêu nào từ {start.isoformat()} đến {end.isoformat()}.", {}

        daily_totals: dict[str, int] = {}
        for tx_date, net_amount in rows:
            key = tx_date.isoformat()
            daily_totals[key] = daily_totals.get(key, 0) + net_amount

        points = []
        cursor = start
        while cursor <= end:
            key = cursor.isoformat()
            points.append({"label": f"{cursor.day}/{cursor.month}", "value": daily_totals.get(key, 0)})
            cursor += timedelta(days=1)

        summary = "; ".join(f"{p['label']}: {p['value']:,}đ" for p in points if p["value"])
        period_label = f"{start.strftime('%d/%m')} → {end.strftime('%d/%m')}"
        content = f"Đã hiển thị biểu đồ chi tiêu theo ngày ({period_label}). Số liệu: {summary}."
        return content, {
            "chart_type": "line",
            "title": f"Chi tiêu theo ngày — {period_label}",
            "data": points,
        }

    return [
        chart_spending_by_category, chart_income_vs_expense, chart_period_comparison,
        chart_goal_progress, chart_category_over_time, chart_spending_by_day,
    ]


def build_dashboard_tools(user_id: int) -> list[BaseTool]:
    """Tool that renders a compact financial overview widget in the chat UI — every
    number computed here from the DB the same way the full /user/dashboard page is,
    stashed as the ToolMessage's artifact so the model can't restate a drifted figure."""

    @tool(response_format="content_and_artifact")
    async def request_dashboard_summary(period: str = "") -> tuple[str, dict]:
        """Hiển thị một widget tổng quan tài chính thu gọn ngay trong khung chat: thu/chi/
        chênh lệch thu chi trong kỳ, tỉ lệ tiết kiệm, danh mục chi nhiều nhất, tình trạng
        ngân sách, và tiến độ mục tiêu tiết kiệm — tất cả tính thẳng từ dữ liệu thật của
        người dùng.

        Dùng công cụ này khi người dùng hỏi tổng quan kiểu "tình hình tài chính tháng này thế
        nào", "cho tôi xem tổng quan/dashboard", thay vì liệt kê từng con số rời rạc bằng văn
        bản dài dòng. Nếu người dùng chỉ hỏi MỘT khía cạnh cụ thể (chỉ ngân sách, chỉ mục
        tiêu, chỉ biểu đồ), dùng công cụ chuyên biệt tương ứng thay vì công cụ này.

        LƯU Ý QUAN TRỌNG: artifact trả về có trường `balance` = thu trừ chi TRONG KỲ (dòng
        tiền ròng của tháng đó) — KHÔNG PHẢI số dư tài khoản/ví thật của người dùng (số đó
        chỉ có ở công cụ ví, không phải công cụ này). Khi nhận xét bằng lời, gọi đúng là
        "chênh lệch thu chi"/"dòng tiền ròng tháng này", tuyệt đối không gọi là "số dư" —
        một tháng chi nhiều hơn thu (bình thường) sẽ ra số âm ở đây, không có nghĩa là tài
        khoản của người dùng đang âm thật.

        Args:
            period: Tháng cần xem, định dạng "YYYY-MM". Để trống để dùng tháng hiện tại.
        """
        resolved_period = period or date.today().strftime("%Y-%m")
        async with AsyncSessionLocal() as session:
            income, expense = await income_expense_totals(session, user_id, resolved_period)
            balance = income - expense
            savings_rate = round((income - expense) / income * 100, 1) if income > 0 else None

            breakdown = await spending_by_category(session, user_id, resolved_period)
            top_category = {"name": breakdown[0][0], "amount": breakdown[0][1]} if breakdown else None

            start, end = period_bounds(resolved_period)
            budgets = (
                await session.execute(select(Budget).where(Budget.user_id == user_id, Budget.period == resolved_period))
            ).scalars().all()
            over_limit = 0
            for b in budgets:
                spent = await category_spent_range(session, user_id, b.category_id, start, end)
                if b.limit_amount and spent > b.limit_amount:
                    over_limit += 1

            goals = (await session.execute(select(Goal).where(Goal.user_id == user_id))).scalars().all()

        artifact = {
            "period": resolved_period,
            "income": income,
            "expense": expense,
            "balance": balance,
            "savings_rate": savings_rate,
            "top_category": top_category,
            "budget": {"total": len(budgets), "over_limit": over_limit},
            "goals": {
                "count": len(goals),
                "total_saved": sum(g.saved_amount for g in goals),
                "total_target": sum(g.target_amount for g in goals),
            },
        }
        content = (
            f"Đã hiển thị tổng quan tài chính tháng {resolved_period}: thu {income:,}đ, chi {expense:,}đ, "
            f"chênh lệch thu chi {balance:,}đ."
        )
        return content, artifact

    return [request_dashboard_summary]


def build_budget_card_tools(user_id: int) -> list[BaseTool]:
    """Tool that renders a single-category budget status card in the chat UI — computed
    from the DB the same way /user/budget is, stashed as the ToolMessage's artifact."""

    @tool(response_format="content_and_artifact")
    async def request_budget_card(category: str, period: str = "") -> tuple[str, dict]:
        """Hiển thị một thẻ ngân sách thu gọn ngay trong khung chat cho MỘT danh mục cụ thể:
        đã chi bao nhiêu / hạn mức, còn lại bao nhiêu, còn bao nhiêu ngày trong kỳ.

        Dùng công cụ này khi người dùng hỏi về ngân sách của MỘT danh mục cụ thể (ví dụ "ngân
        sách ăn uống thế nào", "tôi còn bao nhiêu tiền cho mua sắm tháng này") — thay vì trả
        lời bằng văn bản. Nếu người dùng hỏi về nhiều danh mục hoặc toàn bộ ngân sách cùng lúc,
        dùng `get_budget_status` thay vì công cụ này.

        Args:
            category: Tên danh mục chi tiêu cần xem (ví dụ "Ăn uống").
            period: Tháng cần xem, định dạng "YYYY-MM". Để trống để dùng tháng hiện tại.
        """
        resolved_period = period or date.today().strftime("%Y-%m")
        async with AsyncSessionLocal() as session:
            # Matched in Python, not SQL — SQLite's LOWER() doesn't fold Vietnamese
            # diacritics, so func.lower() would silently never match here.
            chi_categories = (
                await session.scalars(
                    select(Category).where(
                        Category.type == TxType.chi, or_(Category.user_id.is_(None), Category.user_id == user_id)
                    )
                )
            ).all()
            cat = next((c for c in chi_categories if c.name.lower() == category.lower()), None)
            if cat is None:
                return f"Không tìm thấy danh mục chi tiêu '{category}'.", {}

            budget = await session.scalar(
                select(Budget).where(
                    Budget.user_id == user_id, Budget.category_id == cat.id, Budget.period == resolved_period
                )
            )
            if budget is None:
                return f"Chưa có ngân sách cho danh mục '{cat.name}' trong tháng {resolved_period}.", {}

            start, end = period_bounds(resolved_period)
            spent = await category_spent_range(session, user_id, cat.id, start, end)

        remaining = budget.limit_amount - spent
        days_left = max(0, (end - date.today()).days)

        artifact = {
            "category": cat.name,
            "icon": cat.icon,
            "color": cat.color,
            "period": resolved_period,
            "spent": spent,
            "limit": budget.limit_amount,
            "remaining": remaining,
            "days_left": days_left,
        }
        content = (
            f"Đã hiển thị thẻ ngân sách '{cat.name}' tháng {resolved_period}: đã chi {spent:,}đ / "
            f"hạn mức {budget.limit_amount:,}đ, còn lại {remaining:,}đ."
        )
        return content, artifact

    return [request_budget_card]
