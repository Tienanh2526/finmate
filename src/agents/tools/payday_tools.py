from langchain_core.tools import BaseTool, tool

from src.db.base import AsyncSessionLocal
from src.db.models import User


def build_payday_tools(user_id: int) -> list[BaseTool]:
    """Tool that lets the user declare their own payday/salary instead of waiting for
    the dashboard to detect or estimate it (frontend/lib/analytics.ts
    estimateNextPayday) — a user-declared value always takes priority there."""

    @tool
    async def set_payday_and_salary(payday_day_of_month: int, salary_amount: int = 0) -> str:
        """Ghi nhận ngày nhận lương (và số tiền lương nếu người dùng có nói) mà người
        dùng TỰ NÓI RA — dùng khi người dùng chủ động cho biết lương của họ vào ngày
        nào trong tháng (ví dụ "lương tôi vào ngày 25 hàng tháng", "tôi nhận lương 15
        triệu vào mùng 5"). Giá trị này sẽ được dùng làm ngày nhận lương chính thức
        trên trang Tổng quan, ưu tiên hơn mọi suy đoán tự động.

        KHÔNG cần chờ phê duyệt (đây là thông tin cá nhân, không phải hành động tài
        chính) — nhưng người dùng có thể tự sửa lại ở trang Cài đặt bất kỳ lúc nào.
        KHÔNG tự đoán ngày hoặc số tiền nếu người dùng chưa nói rõ — chỉ gọi công cụ
        này khi có ít nhất ngày nhận lương cụ thể.

        Args:
            payday_day_of_month: Ngày trong tháng nhận lương, từ 1 đến 31.
            salary_amount: Số tiền lương (VND nguyên), để 0 nếu người dùng không nói rõ.
        """
        if not (1 <= payday_day_of_month <= 31):
            return "Ngày nhận lương phải từ 1 đến 31."
        if salary_amount < 0:
            return "Số tiền lương không hợp lệ."

        async with AsyncSessionLocal() as session:
            user = await session.get(User, user_id)
            if user is None:
                return "Không tìm thấy người dùng."
            user.payday_day_of_month = payday_day_of_month
            if salary_amount > 0:
                user.expected_salary_amount = salary_amount
            await session.commit()

        salary_note = f", lương {salary_amount:,}đ" if salary_amount > 0 else ""
        return f"Đã ghi nhớ: nhận lương vào ngày {payday_day_of_month} hàng tháng{salary_note}. Bạn có thể sửa lại ở Cài đặt bất kỳ lúc nào."

    return [set_payday_and_salary]
