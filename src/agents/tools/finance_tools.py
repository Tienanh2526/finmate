import ast
import operator

from langchain_core.tools import tool

from src.services.knowledge_base import search_knowledge_base

# Safe operator mapping for calculator
_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


@tool(response_format="content_and_artifact")
async def search_knowledge(query: str) -> tuple[str, dict]:
    """Tra cứu tài liệu kiến thức tài chính cá nhân thật (RAG) để trả lời các câu hỏi tư vấn
    chung về lập ngân sách, tiết kiệm, trả nợ (KHÔNG phải để tra dữ liệu giao dịch/ngân sách
    riêng của người dùng — dùng get_transactions/get_budget_status/get_goals cho việc đó).

    LUÔN gọi công cụ này trước khi đưa ra lời khuyên tài chính chung, thay vì tự bịa lời
    khuyên; nếu không tìm thấy tài liệu phù hợp thì nói rõ là không có tài liệu, không tự
    suy diễn. Kết quả trả về ghi rõ [Nguồn: <tên tài liệu>] cho từng đoạn CHỈ để nội bộ đối
    chiếu — giao diện đã tự hiển thị danh sách nguồn riêng ở sidebar, nên câu trả lời cuối
    cùng cho người dùng TUYỆT ĐỐI KHÔNG được lặp lại tên tài liệu/nguồn đó, chỉ trả lời tự
    nhiên bằng nội dung đã tra cứu được, và PHẢI kết thúc bằng `suggest_replies` gợi ý bước
    tiếp theo thay vì một câu hỏi mở chung chung.

    Args:
        query: Câu hỏi hoặc chủ đề cần tra cứu (ví dụ: "quỹ dự phòng khẩn cấp nên để bao nhiêu")
    """
    results = await search_knowledge_base(query, k=3)
    if not results:
        return "Không tìm thấy tài liệu nào phù hợp trong cơ sở kiến thức cho câu hỏi này.", {
            "citations": [], "query": query, "result_count": 0,
        }

    content = "\n\n".join(f"[Nguồn: {title}]\n{text}" for title, text in results)
    citations = [
        {"title": title, "url": "", "cited_text": None, "source_tier": "internal"}
        for title, _text in results
    ]
    return content, {"citations": citations, "query": query, "result_count": len(results)}


@tool
def simulate(expression: str) -> str:
    """Tính một biểu thức số học AN TOÀN, CHỈ dùng cho mô phỏng/giả định what-if do người dùng
    tự đưa ra số liệu (ví dụ "nếu mỗi tháng tôi để dành 2 triệu thì 6 tháng nữa được bao
    nhiêu?", "nếu tăng thu nhập 10% thì số dư cuối tháng là bao nhiêu?").

    TUYỆT ĐỐI KHÔNG dùng công cụ này để tổng hợp/cộng dồn dữ liệu giao dịch thật — tự chọn
    dòng nào để cộng rất dễ sai (bỏ sót giao dịch, sai khoảng thời gian). Với mọi câu hỏi về số
    liệu thật của người dùng (tổng chi, tổng thu, số dư, so sánh danh mục...), PHẢI dùng
    get_spending_summary hoặc get_budget_status — những công cụ đó tính sẵn bằng SQL.

    Hỗ trợ: +, -, *, /, //, %, ** và dấu ngoặc.

    Args:
        expression: Biểu thức cần tính, chỉ gồm số liệu người dùng tự đưa ra
            (ví dụ: "2000000 * 6")

    Returns:
        Kết quả tính toán
    """
    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval_node(tree.body)
        return str(result)
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError) as e:
        return f"Lỗi tính toán: {e}"


def _eval_node(node: ast.AST) -> float:
    """Recursively evaluate AST node using safe operators only."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported constant type: {type(node.value)}")
    elif isinstance(node, ast.UnaryOp):
        op_func = _SAFE_OPERATORS.get(type(node.op))
        if op_func is None:
            raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
        return op_func(_eval_node(node.operand))
    elif isinstance(node, ast.BinOp):
        op_func = _SAFE_OPERATORS.get(type(node.op))
        if op_func is None:
            raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
        return op_func(_eval_node(node.left), _eval_node(node.right))
    else:
        raise ValueError(f"Unsupported expression: {type(node).__name__}")
