"""Tool that renders a "spending personality" insight card — every number computed
straight from real transactions (category concentration, weekend ratio, month-to-month
volatility, savings rate, late-night spending), never guessed or invented by the model.
The model's job is to narrate around these real numbers, not to author them — same
"real data in, model narrates" split as every other widget tool in this package."""

from datetime import time

from langchain_core.tools import BaseTool, tool
from sqlalchemy import select

from src.db.base import AsyncSessionLocal
from src.db.models import Transaction, TxType
from src.services.analytics import income_expense_totals_range, spending_by_category_range
from src.services.period import period_bounds, shift_period

# Late-night window is intentionally wide (22:00–05:00) — a loose "late" signal, not a
# precise cutoff. Below this many time-tagged transactions, the % would swing wildly on
# one or two data points, so it's left out of the artifact entirely rather than shown
# with false confidence.
_LATE_NIGHT_START = time(22, 0)
_LATE_NIGHT_END = time(5, 0)
_MIN_TIMED_SAMPLE = 5
_MIN_TRANSACTIONS = 5


def build_personality_tools(user_id: int) -> list[BaseTool]:
    @tool(response_format="content_and_artifact")
    async def analyze_spending_personality(months: int = 3) -> tuple[str, dict]:
        """Phân tích thói quen chi tiêu thành một thẻ "chân dung chi tiêu" trong khung chat: danh
        mục chiếm tỉ trọng lớn nhất, tỉ lệ chi cuối tuần, độ biến động chi tiêu giữa các tháng, tỉ
        lệ tiết kiệm, và (nếu đủ dữ liệu có giờ) tỉ lệ chi tiêu muộn về đêm.

        Dùng khi người dùng hỏi kiểu "tôi là người chi tiêu như thế nào", "phân tích tính cách chi
        tiêu của tôi" — không phải câu hỏi về một con số cụ thể (dùng `chart_*`/
        `request_dashboard_summary` cho việc đó).

        QUAN TRỌNG khi trả lời sau khi gọi: CHỈ dùng đúng số liệu trong artifact — TUYỆT ĐỐI KHÔNG
        tự bịa thêm đặc điểm tính cách không có trong số liệu. Nếu `late_night_pct` là null, đừng
        nhắc gì tới thói quen ban đêm (chưa đủ giao dịch có ghi giờ thật — chỉ CSV/đồng bộ ngân
        hàng mới có, nhập tay/OCR thì không). Widget đã hiển thị đủ từng con số — câu trả lời CHỈ
        viết 1-2 câu nhận xét tổng quan, TUYỆT ĐỐI KHÔNG liệt kê lại từng chỉ số (sẽ bị cắt bỏ khỏi
        câu trả lời, khiến câu mở đầu đứng một mình trông như lỗi) và KHÔNG kết câu mở đầu bằng dấu
        hai chấm như thể sắp liệt kê tiếp.

        Args:
            months: Số tháng gần nhất để phân tích, mặc định 3.
        """
        async with AsyncSessionLocal() as session:
            latest_date = await session.scalar(
                select(Transaction.tx_date)
                .where(Transaction.user_id == user_id, Transaction.type == TxType.chi)
                .order_by(Transaction.tx_date.desc())
                .limit(1)
            )
            if not latest_date:
                return "Người dùng chưa có giao dịch chi tiêu nào để phân tích.", {}

            end_period = latest_date.strftime("%Y-%m")
            span = max(1, months)
            start_period = shift_period(end_period, -(span - 1))
            start, _ = period_bounds(start_period)
            _, end = period_bounds(end_period)

            chi_rows = (
                await session.execute(
                    select(Transaction.tx_date, Transaction.tx_time, Transaction.amount).where(
                        Transaction.user_id == user_id,
                        Transaction.type == TxType.chi,
                        Transaction.tx_date.between(start, end),
                    )
                )
            ).all()
            if len(chi_rows) < _MIN_TRANSACTIONS:
                return (
                    f"Chưa đủ giao dịch chi tiêu trong {span} tháng gần đây để phân tích thói quen "
                    f"(cần ít nhất {_MIN_TRANSACTIONS} giao dịch, hiện có {len(chi_rows)}).",
                    {},
                )

            income, expense = await income_expense_totals_range(session, user_id, start, end)
            savings_rate = round((income - expense) / income * 100, 1) if income > 0 else None

            breakdown = await spending_by_category_range(session, user_id, start, end)
            top_category_name = breakdown[0][0] if breakdown else None
            top_category_pct = round(breakdown[0][1] / expense * 100, 1) if breakdown and expense > 0 else None

            weekend_amount = sum(abs(amount) for tx_date, _, amount in chi_rows if tx_date.weekday() >= 5)
            weekend_pct = round(weekend_amount / expense * 100, 1) if expense > 0 else None

            monthly_totals: dict[str, int] = {}
            for tx_date, _, amount in chi_rows:
                key = tx_date.strftime("%Y-%m")
                monthly_totals[key] = monthly_totals.get(key, 0) + abs(amount)
            volatility_pct = None
            if len(monthly_totals) >= 2:
                values = list(monthly_totals.values())
                mean = sum(values) / len(values)
                if mean > 0:
                    variance = sum((v - mean) ** 2 for v in values) / len(values)
                    volatility_pct = round((variance**0.5) / mean * 100, 1)

            timed_rows = [(tx_date, tx_time, amount) for tx_date, tx_time, amount in chi_rows if tx_time is not None]
            late_night_pct = None
            if len(timed_rows) >= _MIN_TIMED_SAMPLE:
                timed_total = sum(abs(amount) for _, _, amount in timed_rows)
                late_night_amount = sum(
                    abs(amount)
                    for _, tx_time, amount in timed_rows
                    if tx_time >= _LATE_NIGHT_START or tx_time < _LATE_NIGHT_END
                )
                late_night_pct = round(late_night_amount / timed_total * 100, 1) if timed_total > 0 else None

        period_label = end_period if span == 1 else f"{start_period} → {end_period}"
        artifact = {
            "period_label": period_label,
            "top_category_name": top_category_name,
            "top_category_pct": top_category_pct,
            "weekend_pct": weekend_pct,
            "volatility_pct": volatility_pct,
            "savings_rate": savings_rate,
            "late_night_pct": late_night_pct,
            "late_night_sample_size": len(timed_rows),
        }
        content = (
            f"Đã phân tích thói quen chi tiêu {period_label}: danh mục lớn nhất "
            f"{top_category_name or 'không rõ'} ({top_category_pct if top_category_pct is not None else 0}% tổng chi), "
            f"{weekend_pct if weekend_pct is not None else 0}% chi vào cuối tuần, độ biến động chi tiêu giữa các tháng "
            f"{volatility_pct if volatility_pct is not None else 'chưa đủ dữ liệu'}%, tỉ lệ tiết kiệm "
            f"{savings_rate if savings_rate is not None else 'không rõ'}%."
        )
        return content, artifact

    return [analyze_spending_personality]
