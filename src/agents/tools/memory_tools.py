from langchain_core.tools import BaseTool, tool
from sqlalchemy import func, select

from src.db.base import AsyncSessionLocal
from src.db.models import UserMemory

MAX_FACT_LENGTH = 300
# A rolling window, not unbounded storage — old facts age out once a user accumulates
# enough that the oldest ones are unlikely to still matter.
MAX_MEMORIES_PER_USER = 50


def build_memory_tools(user_id: int) -> list[BaseTool]:
    """Tool that lets the agent remember a durable, qualitative fact about the user —
    never a financial number (those must always be recomputed from real transaction
    data, never cached as 'memory' — see QUY TẮC SỐ LIỆU BẮT BUỘC in graph.py)."""

    @tool
    async def remember_preference(fact: str) -> str:
        """Ghi nhớ một thông tin định tính, bền vững về người dùng để dùng cho các lần
        trò chuyện sau — sở thích, hoàn cảnh sống, mục tiêu dài hạn (ví dụ "Ăn chay",
        "Làm freelance, thu nhập không đều", "Mục tiêu nghỉ hưu ở tuổi 45"). TUYỆT ĐỐI
        KHÔNG dùng để lưu số liệu tài chính (số dư, số tiền cụ thể, tên giao dịch) — những
        thứ đó luôn phải tính lại từ dữ liệu thật, không được lưu như một "trí nhớ" cố định
        vì có thể lỗi thời.

        KHÔNG cần chờ người dùng phê duyệt (đây không phải hành động tài chính), nhưng
        người dùng có thể tự xem và xoá bất kỳ lúc nào ở trang Cài đặt > Bộ nhớ AI — sau
        khi gọi công cụ này, có thể nhắc ngắn gọn rằng họ có thể chỉnh sửa việc này sau.

        Args:
            fact: Thông tin cần nhớ, viết ngắn gọn ở ngôi thứ ba, không phải câu hỏi.
        """
        content = fact.strip()
        if not content:
            return "Không có nội dung để ghi nhớ."
        content = content[:MAX_FACT_LENGTH]

        async with AsyncSessionLocal() as session:
            existing = await session.scalar(
                select(UserMemory).where(UserMemory.user_id == user_id, UserMemory.content == content)
            )
            if existing is not None:
                return "Đã ghi nhớ điều này từ trước rồi."

            count = await session.scalar(select(func.count(UserMemory.id)).where(UserMemory.user_id == user_id))
            if count is not None and count >= MAX_MEMORIES_PER_USER:
                oldest = await session.scalar(
                    select(UserMemory)
                    .where(UserMemory.user_id == user_id)
                    .order_by(UserMemory.created_at)
                    .limit(1)
                )
                if oldest is not None:
                    await session.delete(oldest)

            session.add(UserMemory(user_id=user_id, content=content))
            await session.commit()

        return f"Đã ghi nhớ: {content}"

    return [remember_preference]
