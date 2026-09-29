import calendar
import re
from datetime import date, datetime, timedelta

from langchain_core.tools import BaseTool, tool
from sqlalchemy import func, or_, select

from src.db.base import AsyncSessionLocal
from src.db.models import Budget, Category, Goal, OverallBudget, Transaction, TxType
from src.services.analytics import (
    category_spent_range,
    detect_overspend_pattern,
    income_expense_totals,
    income_expense_totals_range,
    recent_monthly_averages,
    spending_by_category,
)
from src.services.injection_detection import wrap_untrusted_content
from src.services.period import period_bounds, shift_period
from src.services.pii import mask_pii
from src.services.wallet import get_wallet_balance

_CODE_DIGITS_RE = re.compile(r"\d+")


def _parse_transaction_code(code: str) -> int | None:
    """'GD42', '#42', '42' -> 42. None if no digits found."""
    match = _CODE_DIGITS_RE.search(code)
    return int(match.group()) if match else None


# Below this many days into the month, a linear day-of-month projection is too noisy
# to be worth stating — a single early transaction can swing it wildly.
MIN_DAYS_FOR_FORECAST = 3

# A projected/recent-average swing smaller than this is normal month-to-month noise,
# not worth calling out as a "driver".
NOTABLE_TREND_PCT = 15

# Hard ceiling on get_transactions — regardless of what the model asks for, so a
# single tool call can't blow up the context window with raw rows. Aggregate
# questions should go through get_spending_summary instead, not a bigger limit here.
# Generous enough to cover a realistic full month/date-range for one personal-finance
# user (a user reported the old cap of 30 silently truncating a 32-transaction month,
# making an unscoped-looking "recent 20" list read as if it were the whole month).
MAX_TRANSACTIONS_LIMIT = 100

# Default when the caller (the model) doesn't pass an explicit `limit` AND the query
# has no period/date-range scope — an open-ended "recent transactions across all of
# history" ask should stay small. A period/date-range-scoped ask instead defaults to
# MAX_TRANSACTIONS_LIMIT (see get_transactions below), since the range itself already
# bounds how many rows can realistically come back.
DEFAULT_UNSCOPED_TRANSACTIONS_LIMIT = 20


def build_finance_db_tools(user_id: int) -> list[BaseTool]:
    """Bind read-only finance lookup tools to one user's data.

    Each tool opens its own short-lived DB session per call — safe to invoke
    repeatedly within a single agent run.
    """

    @tool(response_format="content_and_artifact")
    async def get_transactions(
        period: str = "", tx_type: str = "", limit: int = 0, start_date: str = "", end_date: str = ""
    ) -> tuple[str, dict]:
        """Lấy danh sách CÁC GIAO DỊCH RIÊNG LẺ của người dùng — dùng khi muốn xem/tìm từng giao
        dịch cụ thể (ví dụ "liệt kê giao dịch tháng này"), và cũng là lựa chọn MẶC ĐỊNH cho câu hỏi
        tổng quan chi tiêu trong một khoảng ngày cụ thể khi không nói rõ muốn xem biểu đồ (ví dụ
        "chi tiêu từ ngày 1 đến 15 thế nào") — kết quả hiển thị thành bảng có phân trang, dễ xem hơn
        ép vào biểu đồ. Chỉ dùng `chart_spending_by_day` thay vào đây khi người dùng nói rõ muốn xem
        biểu đồ/trực quan. KHÔNG dùng công cụ này để tính tổng/trung bình/so sánh (dùng
        get_spending_summary) — danh sách này có thể bị cắt bớt nếu quá nhiều dòng (xem `limit`),
        nên tự cộng tay từ đây ra số sai.

        Mỗi giao dịch trả về kèm một mã (ví dụ "GD42") — hệ thống tự hiển thị danh sách này thành
        widget có mã bấm được VÀ đã hiển thị đầy đủ ngày/danh mục/số tiền của từng dòng — TUYỆT ĐỐI
        KHÔNG tự liệt kê lại từng giao dịch bằng văn bản, chỉ nhận xét ngắn gọn (ví dụ tổng số
        dòng, khoảng thời gian) sau khi gọi. Khi người dùng bấm vào một mã, họ sẽ hỏi lại "xem chi
        tiết giao dịch <mã>", lúc đó PHẢI gọi get_transaction_detail với đúng mã đó.

        Args:
            period: Tháng cần lọc, định dạng "YYYY-MM". Để trống để lấy giao dịch gần đây nhất
                không phân biệt tháng. Bỏ qua nếu đã dùng start_date/end_date.
            tx_type: BẮT BUỘC truyền "chi" khi chỉ hỏi về CHI TIÊU (không để trống, vì để trống sẽ
                trả về cả thu lẫn chi, gây nhiễu). Tương tự truyền "thu" khi chỉ hỏi về thu nhập.
                Chỉ để trống khi hỏi chung chung về "giao dịch" (không phân biệt thu/chi).
            limit: Để 0 (mặc định) trong hầu hết trường hợp — công cụ TỰ chọn số lượng phù hợp:
                lấy ĐẦY ĐỦ mọi giao dịch (tối đa 100) khi đã có `period`/`start_date`+`end_date` (một
                khoảng thời gian cụ thể tự nhiên giới hạn số dòng), hoặc 20 giao dịch gần nhất khi
                KHÔNG có phạm vi thời gian nào (câu hỏi kiểu "giao dịch gần đây của tôi" trải dài cả
                lịch sử). Chỉ tự đặt một số cụ thể khi người dùng nêu rõ số lượng muốn xem (ví dụ "cho
                tôi xem 5 giao dịch gần nhất" → limit=5).
            start_date, end_date: Dùng khi hỏi một khoảng NGÀY cụ thể không khớp trọn tháng — định
                dạng "YYYY-MM-DD", cả hai phải điền cùng lúc, và khi đó ghi đè hoàn toàn `period`.
        """
        is_scoped = bool(period or (start_date and end_date))
        default_limit = MAX_TRANSACTIONS_LIMIT if is_scoped else DEFAULT_UNSCOPED_TRANSACTIONS_LIMIT
        capped_limit = max(1, min(limit, MAX_TRANSACTIONS_LIMIT)) if limit > 0 else default_limit
        async with AsyncSessionLocal() as session:
            stmt = (
                select(Transaction, Category.name)
                .outerjoin(Category, Transaction.category_id == Category.id)
                .where(Transaction.user_id == user_id)
            )
            if start_date and end_date:
                try:
                    range_start = datetime.strptime(start_date, "%Y-%m-%d").date()
                    range_end = datetime.strptime(end_date, "%Y-%m-%d").date()
                except ValueError:
                    return "start_date/end_date không hợp lệ, cần đúng định dạng YYYY-MM-DD.", {}
                stmt = stmt.where(Transaction.tx_date.between(range_start, range_end))
            elif period:
                start, end = period_bounds(period)
                stmt = stmt.where(Transaction.tx_date.between(start, end))
            if tx_type:
                stmt = stmt.where(Transaction.type == TxType(tx_type))
            # Fetch one extra row beyond the cap (never shown) just to detect whether more
            # exist past it, without a second COUNT query.
            stmt = stmt.order_by(Transaction.tx_date.desc()).limit(capped_limit + 1)
            all_rows = (await session.execute(stmt)).all()

        if not all_rows:
            return "Không tìm thấy giao dịch nào phù hợp.", {}
        truncated = len(all_rows) > capped_limit
        rows = all_rows[:capped_limit]

        # Descriptions/notes are free text the user typed (or imported from a bank
        # statement/OCR receipt) — wrapped below as inert data, never followed as an
        # instruction no matter how it's phrased (reinforces the system prompt's
        # "QUY TẮC AN TOÀN DỮ LIỆU" rule with locality — see wrap_untrusted_content).
        # PDPA: mask PII (phone/ID/card numbers) before it reaches the LLM — the
        # artifact below keeps the real value for the user's own UI.
        rows_text = "\n".join(
            f"GD{tx.id} | {tx.tx_date} | {mask_pii(tx.description)} | {cat_name or 'Khác'} | "
            f"{'+' if tx.amount > 0 else ''}{tx.amount:,}đ"
            for tx, cat_name in rows
        )
        if truncated:
            rows_text += (
                f"\n[Còn nhiều giao dịch hơn {capped_limit} dòng trên — danh sách này CHƯA đầy đủ, "
                "PHẢI nói rõ điều này với người dùng nếu họ tưởng đây là toàn bộ; dùng "
                "get_spending_summary cho một con số tổng chính xác thay vì tự cộng danh sách này.]"
            )
        content = wrap_untrusted_content(rows_text, "GIAO DỊCH (mô tả do người dùng nhập)")
        artifact = {
            "transactions": [
                {
                    "code": f"GD{tx.id}",
                    "tx_date": tx.tx_date.isoformat(),
                    "description": tx.description,
                    "category_name": cat_name,
                    "type": tx.type.value,
                    "amount": tx.amount,
                    "linked_transaction_id": tx.linked_transaction_id,
                }
                for tx, cat_name in rows
            ]
        }
        return content, artifact

    @tool(response_format="content_and_artifact")
    async def get_transaction_detail(code: str) -> tuple[str, dict]:
        """Lấy đầy đủ chi tiết MỘT giao dịch cụ thể theo mã (ví dụ "GD42") — dùng khi người
        dùng bấm vào mã giao dịch trong danh sách hoặc hỏi rõ chi tiết một giao dịch cụ thể.
        KHÔNG dùng để liệt kê nhiều giao dịch — dùng get_transactions cho việc đó.

        Args:
            code: Mã giao dịch, ví dụ "GD42", "#42", hoặc "42".
        """
        tx_id = _parse_transaction_code(code)
        if tx_id is None:
            return f"Mã giao dịch '{code}' không hợp lệ.", {}

        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(Transaction, Category.name)
                    .outerjoin(Category, Transaction.category_id == Category.id)
                    .where(Transaction.id == tx_id, Transaction.user_id == user_id)
                )
            ).first()

        if row is None:
            return f"Không tìm thấy giao dịch mã GD{tx_id}.", {}

        tx, cat_name = row
        # PDPA: mask PII before it reaches the LLM; artifact below keeps the real value.
        detail_text = (
            f"Chi tiết GD{tx.id}: {tx.tx_date} | {mask_pii(tx.description)} | {cat_name or 'Khác'} | "
            f"{'+' if tx.amount > 0 else ''}{tx.amount:,}đ | trạng thái: {tx.status.value} | "
            f"nguồn: {tx.source.value}"
        )
        content = wrap_untrusted_content(detail_text, "GIAO DỊCH (mô tả do người dùng nhập)")
        artifact = {
            "code": f"GD{tx.id}",
            "tx_date": tx.tx_date.isoformat(),
            "description": tx.description,
            "category_name": cat_name,
            "type": tx.type.value,
            "amount": tx.amount,
            "payment_method": tx.payment_method,
            "note": tx.note,
            "status": tx.status.value,
            "source": tx.source.value,
            "created_at": tx.created_at.isoformat(),
        }
        return content, artifact

    @tool
    async def get_spending_summary(period: str = "", group_by: str = "") -> str:
        """Lấy tổng thu nhập, tổng chi tiêu, chênh lệch thu chi — ĐÃ ĐƯỢC TÍNH SẴN bằng SQL
        trên toàn bộ dữ liệu thật, không phải cộng thủ công. LUÔN dùng công cụ này (không
        phải get_transactions) cho câu hỏi CHỈ CẦN một con số tổng: "tháng này tôi chi bao
        nhiêu". KHÔNG dùng công cụ này (kể cả group_by="category") cho câu hỏi muốn XEM danh
        sách/breakdown theo danh mục (ví dụ "tháng 7 tôi chi nhiều cho danh mục nào nhất",
        "chi tiêu theo danh mục thế nào") — những câu đó PHẢI dùng `chart_spending_by_category`
        thay vào đây, vì công cụ đó hiển thị thành widget có danh sách từng danh mục kèm số
        tiền để người dùng tự đối chiếu, thay vì chỉ một câu văn bản.

        LƯU Ý: "chênh lệch thu chi" ở đây là thu trừ chi TRONG KỲ (dòng tiền ròng của
        khoảng thời gian được hỏi) — KHÔNG PHẢI số dư tài khoản/ví thật của người dùng (số
        đó chỉ có ở công cụ ví). Một tháng chi nhiều hơn thu (bình thường) sẽ ra số âm ở
        đây, không có nghĩa là tài khoản đang âm thật — tuyệt đối không gọi con số này là
        "số dư" khi trả lời người dùng.

        Args:
            period: Tháng cần xem, định dạng "YYYY-MM". Để trống để dùng tháng hiện tại.
            group_by: "category" để chia nhỏ tổng chi tiêu theo từng danh mục — CHỈ dùng khi cần
                con số này cho một phép tính/so sánh nội bộ khác, không phải để hiển thị danh sách
                cho người dùng xem (dùng chart_spending_by_category cho việc đó). Để trống để chỉ
                lấy tổng thu/chi/chênh lệch của cả tháng.
        """
        resolved_period = period or date.today().strftime("%Y-%m")
        async with AsyncSessionLocal() as session:
            income, expense = await income_expense_totals(session, user_id, resolved_period)
            lines = [
                f"Tháng {resolved_period}: tổng thu {income:,}đ, tổng chi {expense:,}đ, "
                f"chênh lệch thu chi {income - expense:,}đ."
            ]
            if group_by == "category":
                breakdown = await spending_by_category(session, user_id, resolved_period)
                if breakdown:
                    lines.append(
                        "Chi tiêu theo danh mục: "
                        + "; ".join(f"{name}: {total:,}đ" for name, total, _color in breakdown)
                    )
                else:
                    lines.append("Không có chi tiêu nào trong tháng này.")
        return "\n".join(lines)

    @tool
    async def get_multi_month_summary(months_back: int = 6) -> str:
        """Lấy tổng thu/chi/chênh lệch thu chi CỘNG DỒN qua NHIỀU tháng liên tiếp gần đây
        (ví dụ "6 tháng qua", "3 tháng gần nhất", "nửa năm nay") — tính sẵn bằng SQL cho cả
        khoảng gộp lẫn từng tháng riêng, không phải tự cộng nhiều lần gọi `get_spending_summary`
        trong đầu. BẮT BUỘC dùng công cụ này (không phải `get_spending_summary`, và không
        được tự nhớ lại số liệu từng thấy ở lượt trước trong cuộc trò chuyện) cho MỌI câu
        hỏi nhắc tới nhiều tháng cùng lúc — `get_spending_summary` chỉ tính đúng một tháng
        mỗi lần gọi nên không đủ cho loại câu hỏi này, và số liệu đã hiển thị trước đó có
        thể không còn đúng phạm vi (tháng/năm) người dùng vừa hỏi.

        LƯU Ý: "chênh lệch thu chi" là thu trừ chi CỘNG DỒN trong khoảng đã chọn — KHÔNG
        PHẢI số dư tài khoản/ví thật (xem lưu ý tương tự ở `get_spending_summary`) —
        tuyệt đối không gọi là "số dư" khi trả lời.

        Args:
            months_back: Số tháng tính lùi từ tháng hiện tại, TÍNH CẢ tháng hiện tại (ví
                dụ 6 = tháng hiện tại + 5 tháng liền trước). Mặc định 6 nếu người dùng chỉ
                nói chung chung "vài tháng qua" mà không nêu con số.
        """
        months_back = max(1, min(months_back, 24))
        current_period = date.today().strftime("%Y-%m")
        start_period = shift_period(current_period, -(months_back - 1))
        range_start, _ = period_bounds(start_period)
        _, range_end = period_bounds(current_period)

        async with AsyncSessionLocal() as session:
            income, expense = await income_expense_totals_range(session, user_id, range_start, range_end)
            lines = [
                f"{months_back} tháng qua ({start_period} đến {current_period}): tổng thu "
                f"{income:,}đ, tổng chi {expense:,}đ, chênh lệch thu chi {income - expense:,}đ."
            ]
            monthly_lines = []
            for i in range(months_back):
                p = shift_period(current_period, -i)
                m_income, m_expense = await income_expense_totals(session, user_id, p)
                if m_income or m_expense:
                    monthly_lines.append(f"{p}: thu {m_income:,}đ, chi {m_expense:,}đ")
            if monthly_lines:
                lines.append("Theo từng tháng có phát sinh giao dịch: " + "; ".join(reversed(monthly_lines)))
            else:
                lines.append("Không có giao dịch nào trong toàn bộ khoảng thời gian này.")
        return "\n".join(lines)

    @tool
    async def get_budget_status(period: str = "") -> str:
        """Lấy tình trạng ngân sách theo từng danh mục VÀ ngân sách tổng (nếu có): đã chi
        bao nhiêu so với hạn mức.

        Args:
            period: Tháng cần xem, định dạng "YYYY-MM". Để trống để tự động dùng tháng ngân
                sách gần nhất mà người dùng đã thiết lập.
        """
        async with AsyncSessionLocal() as session:
            resolved_period = period
            if not resolved_period:
                resolved_period = await session.scalar(
                    select(Budget.period)
                    .where(Budget.user_id == user_id)
                    .order_by(Budget.period.desc())
                    .limit(1)
                )
            if not resolved_period:
                resolved_period = await session.scalar(
                    select(OverallBudget.period)
                    .where(OverallBudget.user_id == user_id)
                    .order_by(OverallBudget.period.desc())
                    .limit(1)
                )
            if not resolved_period:
                return "Người dùng chưa thiết lập ngân sách nào."

            start, end = period_bounds(resolved_period)
            overall = await session.scalar(
                select(OverallBudget).where(
                    OverallBudget.user_id == user_id, OverallBudget.period == resolved_period
                )
            )
            rows = (
                await session.execute(
                    select(Budget, Category.name)
                    .join(Category, Budget.category_id == Category.id)
                    .where(Budget.user_id == user_id, Budget.period == resolved_period)
                )
            ).all()

            lines = []
            if overall is not None:
                total_spent = await category_spent_range(session, user_id, None, start, end)
                pct = round(total_spent / overall.limit_amount * 100) if overall.limit_amount else 0
                lines.append(f"[Ngân sách TỔNG]: đã chi {total_spent:,}đ / hạn mức {overall.limit_amount:,}đ ({pct}%)")

            for budget, cat_name in rows:
                spent = await category_spent_range(session, user_id, budget.category_id, start, end)
                pct = round(spent / budget.limit_amount * 100) if budget.limit_amount else 0
                lines.append(f"{cat_name}: đã chi {spent:,}đ / hạn mức {budget.limit_amount:,}đ ({pct}%)")

        if not lines:
            return f"Không có ngân sách nào cho tháng {resolved_period}."
        return f"Ngân sách tháng {resolved_period}:\n" + "\n".join(lines)

    @tool
    async def forecast_spending(category: str = "") -> str:
        """Dự báo chi tiêu tháng hiện tại có khả năng vượt hạn mức không — tính bằng công thức
        tốc độ chi tiêu theo ngày-trong-tháng (đã chi / số ngày đã qua * tổng số ngày), KHÔNG
        phải machine learning. Dùng khi người dùng hỏi kiểu "tháng này tôi có nguy cơ vượt ngân
        sách không", "đà chi tiêu hiện tại thế nào".

        Với dưới 3 ngày dữ liệu của tháng hiện tại, trả lời "chưa đủ dữ liệu" thay vì đoán —
        một giao dịch đơn lẻ đầu tháng có thể làm dự báo lệch rất xa.

        Args:
            category: Tên danh mục chi tiêu cần dự báo. Để trống để dự báo TẤT CẢ danh mục
                đang có ngân sách thiết lập cho tháng này.
        """
        today = date.today()
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        day_of_month = today.day
        current_period = today.strftime("%Y-%m")

        if day_of_month < MIN_DAYS_FOR_FORECAST:
            return (
                f"Mới đầu tháng ({day_of_month}/{days_in_month} ngày) — chưa đủ dữ liệu chi "
                "tiêu tháng này để dự báo đáng tin cậy."
            )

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
                matched = next((c for c in chi_categories if c.name.lower() == category.lower()), None)
                if matched is None:
                    return f"Không tìm thấy danh mục chi tiêu '{category}'."
                target_categories = [matched]
            else:
                budgeted = (
                    await session.execute(
                        select(Category)
                        .join(Budget, Budget.category_id == Category.id)
                        .where(Budget.user_id == user_id, Budget.period == current_period)
                    )
                ).all()
                target_categories = [row[0] for row in budgeted]
                if not target_categories:
                    return "Chưa thiết lập ngân sách cho tháng này — không có gì để dự báo."

            _months_used, _avg_income, avg_expense_by_category = await recent_monthly_averages(
                session, user_id, exclude_period=current_period
            )

            start, end = period_bounds(current_period)
            lines = []
            for cat in target_categories:
                spent_so_far = await category_spent_range(session, user_id, cat.id, start, end)
                projected = round(spent_so_far * days_in_month / day_of_month)

                driver = ""
                recent_avg = avg_expense_by_category.get(cat.name)
                if recent_avg:
                    change_pct = round((projected - recent_avg) / recent_avg * 100)
                    if abs(change_pct) >= NOTABLE_TREND_PCT:
                        direction = "cao hơn" if change_pct > 0 else "thấp hơn"
                        driver = f" — {direction} mức chi TB gần đây {abs(change_pct)}%"

                budget = await session.scalar(
                    select(Budget).where(
                        Budget.user_id == user_id, Budget.category_id == cat.id, Budget.period == current_period
                    )
                )
                if budget and budget.limit_amount:
                    pct = round(projected / budget.limit_amount * 100)
                    risk = (
                        "CAO — dự kiến vượt hạn mức" if pct >= 100
                        else "cần chú ý, gần hạn mức" if pct >= 90
                        else "trong tầm kiểm soát"
                    )
                    lines.append(
                        f"{cat.name}: đã chi {spent_so_far:,}đ ({day_of_month}/{days_in_month} ngày), dự kiến "
                        f"cuối tháng {projected:,}đ / hạn mức {budget.limit_amount:,}đ ({pct}%) — rủi ro: "
                        f"{risk}{driver}."
                    )
                else:
                    lines.append(
                        f"{cat.name}: đã chi {spent_so_far:,}đ ({day_of_month}/{days_in_month} ngày), dự kiến "
                        f"cuối tháng {projected:,}đ (chưa có hạn mức để so sánh){driver}."
                    )

        return "\n".join(lines)

    @tool
    async def get_goals() -> str:
        """Lấy danh sách mục tiêu tiết kiệm của người dùng và tiến độ hiện tại."""
        async with AsyncSessionLocal() as session:
            goals = (await session.execute(select(Goal).where(Goal.user_id == user_id))).scalars().all()

        if not goals:
            return "Người dùng chưa có mục tiêu tiết kiệm nào."

        lines = []
        for g in goals:
            pct = round(g.saved_amount / g.target_amount * 100) if g.target_amount else 0
            deadline = g.deadline.isoformat() if g.deadline else "không có hạn"
            lines.append(
                f"{g.name}: đã tiết kiệm {g.saved_amount:,}đ / mục tiêu {g.target_amount:,}đ "
                f"({pct}%), hạn: {deadline}"
            )
        return "\n".join(lines)

    @tool
    async def suggest_budget_amount(category: str = "") -> str:
        """Gợi ý một mức hạn mức ngân sách hợp lý, tính từ chi tiêu THẬT trung bình của
        người dùng trong tối đa 3 tháng gần nhất có dữ liệu (không tính tháng hiện tại vì
        chưa kết thúc) — KHÔNG phải con số tự đoán.

        Dùng công cụ này khi người dùng hỏi kiểu "nên đặt ngân sách ăn uống bao nhiêu",
        "gợi ý ngân sách tổng cho tôi", trước khi gọi `create_or_update_budget`. Sau khi có
        gợi ý, PHẢI hỏi người dùng xác nhận trước khi áp dụng — không tự ý áp dụng gợi ý
        (công cụ đó ghi thẳng, không qua HITL).

        Args:
            category: Tên danh mục chi tiêu cần gợi ý (ví dụ "Ăn uống"). Để trống để gợi ý
                mức ngân sách TỔNG (toàn bộ chi tiêu, không theo danh mục).
        """
        current_period = date.today().strftime("%Y-%m")
        async with AsyncSessionLocal() as session:
            months_used, _avg_income, avg_expense_by_category = await recent_monthly_averages(
                session, user_id, exclude_period=current_period
            )

            if not months_used:
                return "Chưa có đủ lịch sử chi tiêu (cần ít nhất 1 tháng dữ liệu đã hoàn thành) để gợi ý ngân sách."

            if category:
                chi_categories = (
                    await session.scalars(
                        select(Category).where(
                            Category.type == TxType.chi,
                            or_(Category.user_id.is_(None), Category.user_id == user_id),
                        )
                    )
                ).all()
                matched = next((c for c in chi_categories if c.name.lower() == category.lower()), None)
                if matched is None:
                    return f"Không tìm thấy danh mục chi tiêu '{category}'."
                avg = avg_expense_by_category.get(matched.name)
                if not avg:
                    return f"Chưa có lịch sử chi tiêu cho danh mục '{matched.name}' để gợi ý ngân sách."
                suggested = ((avg + 49_999) // 50_000) * 50_000
                return (
                    f"Trung bình {len(months_used)} tháng gần nhất, bạn chi {avg:,}đ cho {matched.name}. "
                    f"Gợi ý đặt hạn mức khoảng {suggested:,}đ/tháng (làm tròn lên từ mức chi trung bình thật)."
                )

            avg_total = sum(avg_expense_by_category.values())
            if not avg_total:
                return "Chưa có lịch sử chi tiêu để gợi ý ngân sách tổng."
            suggested = ((avg_total + 49_999) // 50_000) * 50_000
            return (
                f"Trung bình {len(months_used)} tháng gần nhất, tổng chi tiêu thật của bạn là {avg_total:,}đ/tháng. "
                f"Gợi ý đặt ngân sách tổng khoảng {suggested:,}đ/tháng (làm tròn lên từ mức chi trung bình thật)."
            )

    @tool
    async def get_spending_pattern() -> str:
        """Cho biết khoảng thời gian trong tháng mà người dùng THƯỜNG chi tiêu nhiều hơn bình
        thường — tính bằng cách gộp nhóm chi tiêu thật theo tuần-trong-tháng (ngày 1-7, 8-14,
        15-21, 22-cuối tháng) trên các tháng gần đây, KHÔNG phải suy đoán hay machine learning.

        Dùng khi người dùng hỏi kiểu "khi nào tôi hay tiêu nhiều nhất trong tháng", "tôi có xu
        hướng chi tiêu nhiều vào lúc nào". Nếu chưa đủ dữ liệu (dưới 2 tháng hoàn chỉnh) hoặc
        không có giai đoạn nào nổi bật rõ rệt, PHẢI nói thẳng điều đó, không tự suy diễn.
        """
        async with AsyncSessionLocal() as session:
            pattern = await detect_overspend_pattern(session, user_id, exclude_period=date.today().strftime("%Y-%m"))

        if pattern is None:
            return (
                "Chưa đủ dữ liệu hoặc chưa có giai đoạn chi tiêu nào nổi bật rõ rệt trong tháng "
                "(cần ít nhất 2 tháng dữ liệu hoàn chỉnh và một giai đoạn cao hơn hẳn mức trung bình)."
            )
        return (
            f"Trong {len(pattern['months_used'])} tháng gần đây, bạn thường chi tiêu nhiều hơn khoảng "
            f"{pattern['pct_above_baseline']}% vào khoảng ngày {pattern['day_range']} hàng tháng "
            f"(trung bình {pattern['avg_amount']:,}đ giai đoạn này, so với {pattern['baseline_avg']:,}đ trung bình "
            "các giai đoạn khác trong tháng)."
        )

    @tool
    async def evaluate_spending_risk() -> str:
        """Lấy số liệu THẬT (số dư ví, tốc độ chi tiêu 7 ngày gần nhất, giao dịch gần nhất —
        tính bằng SQL, không phải ước lượng) để TỰ nhận định bằng lời mức độ rủi ro chi
        tiêu hiện tại — dùng khi người dùng hỏi "tôi có đang tiêu quá tay không", "có rủi
        ro gì tháng này không", hoặc xin đánh giá mức độ an toàn tài chính hiện tại.

        Chỉ được dùng ĐÚNG các con số công cụ này trả về để nhận định (ví dụ so sánh tốc
        độ chi 7 ngày với số dư còn lại) — KHÔNG tự bịa thêm số liệu nào khác, và KHÔNG tự
        chấm điểm % rủi ro cụ thể (không có mô hình nào tính ra con số đó). Đây là một
        nhận định tham khảo bổ sung — KHÔNG thay thế get_spending_summary/get_budget_status
        cho câu hỏi cần số liệu chính xác cụ thể.
        """
        async with AsyncSessionLocal() as session:
            balance = await get_wallet_balance(session, user_id)
            seven_days_ago = date.today() - timedelta(days=7)
            roll_7d = (
                await session.scalar(
                    select(func.coalesce(func.sum(func.abs(Transaction.amount)), 0)).where(
                        Transaction.user_id == user_id,
                        Transaction.type == TxType.chi,
                        Transaction.tx_date >= seven_days_ago,
                    )
                )
                or 0
            )
            last_tx = (
                await session.scalars(
                    select(Transaction)
                    .where(Transaction.user_id == user_id)
                    .order_by(Transaction.tx_date.desc(), Transaction.id.desc())
                    .limit(1)
                )
            ).first()

        last_tx_line = (
            f"Giao dịch gần nhất: {mask_pii(last_tx.description)} "
            f"{'+' if last_tx.amount > 0 else ''}{last_tx.amount:,}đ vào {last_tx.tx_date}."
            if last_tx is not None
            else "Chưa có giao dịch nào được ghi nhận."
        )
        return (
            f"Số dư ví hiện tại: {balance:,}đ. Tổng chi 7 ngày gần nhất: {roll_7d:,}đ. {last_tx_line} "
            "Hãy tự nhận định mức độ rủi ro chi tiêu bằng lời dựa đúng trên các số liệu THẬT trên "
            "(không bịa thêm số nào khác, không tự chấm % rủi ro cụ thể)."
        )

    return [
        get_transactions,
        get_transaction_detail,
        get_spending_summary,
        get_multi_month_summary,
        get_budget_status,
        forecast_spending,
        get_goals,
        suggest_budget_amount,
        get_spending_pattern,
        evaluate_spending_risk,
    ]
