from datetime import date

from langchain_core.tools import BaseTool, tool
from sqlalchemy import or_, select

from src.db.base import AsyncSessionLocal
from src.db.models import Budget, Category, Goal, TxType
from src.services.analytics import recent_monthly_averages


def build_scenario_tools(user_id: int) -> list[BaseTool]:
    """Tools that model the consequence of a hypothetical spending decision. Every
    number is computed here from real transaction history — the model never picks the
    baseline or does the arithmetic itself.
    """

    @tool(response_format="content_and_artifact")
    async def simulate_scenario(changes: dict[str, int], horizon_months: int = 6) -> tuple[str, dict]:
        """Mô phỏng hậu quả của việc thay đổi chi tiêu ở một hoặc nhiều danh mục — dùng khi
        người dùng hỏi kiểu "nếu tôi cắt/tăng X mỗi tháng thì...", "bao lâu thì đủ tiền mua
        Y nếu tôi giảm chi Z". Tính từ trung bình chi tiêu thật vài tháng gần nhất, KHÔNG
        phải suy đoán hay tự cộng trừ trong đầu.

        Trả về: tác động lên dòng tiền hàng tháng, thời gian dự kiến đạt từng mục tiêu tiết
        kiệm nếu dồn hết khoản tiết kiệm thêm vào đó, và các ngân sách khác (không nằm trong
        kịch bản) đang có nguy cơ vượt hạn mức. Kèm theo artifact có timeline từng tháng để
        frontend vẽ biểu đồ dự phóng — không cần tự mô tả số liệu chi tiết bằng lời, chỉ tóm
        tắt ngắn gọn vì widget sẽ hiển thị đầy đủ.

        Args:
            changes: Map tên danh mục chi tiêu -> mức thay đổi hàng tháng (VND nguyên). Âm =
                cắt giảm (ví dụ -500000 nghĩa là chi ít hơn 500,000đ/tháng), dương = chi thêm.
                Ví dụ: {"Ăn uống": -500000, "Giải trí": -200000}.
            horizon_months: Số tháng để chiếu số tiền tiết kiệm thêm tích luỹ (mặc định 6).
        """
        if not changes:
            return "Cần ít nhất một danh mục và mức thay đổi để mô phỏng.", {}
        horizon_months = max(1, horizon_months)

        async with AsyncSessionLocal() as session:
            current_period = date.today().strftime("%Y-%m")
            months_used, avg_income, avg_expense_by_category = await recent_monthly_averages(
                session, user_id, exclude_period=current_period
            )
            if not months_used:
                return "Chưa có đủ dữ liệu giao dịch để mô phỏng kịch bản này (0 tháng có giao dịch).", {}

            chi_categories = (
                await session.scalars(
                    select(Category).where(
                        Category.type == TxType.chi, or_(Category.user_id.is_(None), Category.user_id == user_id)
                    )
                )
            ).all()
            by_name = {c.name.lower(): c.name for c in chi_categories}

            resolved_changes: dict[str, int] = {}
            unknown = []
            warnings = []
            for raw_name, delta in changes.items():
                matched_name = by_name.get(raw_name.lower())
                if matched_name is None:
                    unknown.append(raw_name)
                    continue
                resolved_changes[matched_name] = delta
                current_avg = avg_expense_by_category.get(matched_name, 0)
                if delta < 0 and abs(delta) > current_avg:
                    warnings.append(
                        f"'{matched_name}' hiện chỉ chi trung bình {current_avg:,}đ/tháng — không thể cắt "
                        f"{abs(delta):,}đ, mức cắt khả thi tối đa là {current_avg:,}đ."
                    )

            if unknown:
                return f"Không tìm thấy danh mục chi tiêu: {', '.join(unknown)}. Không thể mô phỏng.", {}

            avg_total_expense = sum(avg_expense_by_category.values())
            monthly_delta = sum(resolved_changes.values())
            extra_monthly_savings = -monthly_delta  # cutting expense (negative delta) frees up cash
            current_net = avg_income - avg_total_expense
            new_net = current_net + extra_monthly_savings

            lines = [
                f"Dựa trên trung bình {len(months_used)} tháng gần nhất có giao dịch: thu nhập TB "
                f"{avg_income:,}đ/tháng, chi tiêu TB {avg_total_expense:,}đ/tháng "
                f"(số dư hiện tại {current_net:,}đ/tháng).",
                f"Với thay đổi đề xuất ({', '.join(f'{n}: {d:+,}đ' for n, d in resolved_changes.items())}): "
                f"số dư hàng tháng mới dự kiến {new_net:,}đ/tháng "
                f"({'tăng' if extra_monthly_savings >= 0 else 'giảm'} {abs(extra_monthly_savings):,}đ so với "
                "hiện tại).",
                f"Sau {horizon_months} tháng, tổng tiền tiết kiệm thêm tích luỹ dự kiến: "
                f"{extra_monthly_savings * horizon_months:,}đ.",
            ]

            goals = (await session.scalars(select(Goal).where(Goal.user_id == user_id))).all()
            active_goals = [g for g in goals if g.saved_amount < g.target_amount]
            projections = []
            if active_goals:
                goal_lines = []
                for g in active_goals:
                    remaining = g.target_amount - g.saved_amount
                    months_needed = None
                    if extra_monthly_savings > 0:
                        months_needed = -(-remaining // extra_monthly_savings)  # ceil division
                        goal_lines.append(
                            f"{g.name}: còn thiếu {remaining:,}đ — nếu dồn hết khoản tiết kiệm thêm vào đây, "
                            f"cần khoảng {months_needed} tháng."
                        )
                    else:
                        goal_lines.append(
                            f"{g.name}: còn thiếu {remaining:,}đ — kịch bản này không tạo thêm khoản tiết "
                            "kiệm nên không rút ngắn được thời gian đạt mục tiêu."
                        )
                    timeline = [
                        {
                            "month": f"T+{i}",
                            "projected_saved": min(
                                g.saved_amount + extra_monthly_savings * i, g.target_amount
                            )
                            if extra_monthly_savings > 0
                            else g.saved_amount,
                        }
                        for i in range(1, horizon_months + 1)
                    ]
                    projections.append(
                        {
                            "goal_name": g.name,
                            "icon": g.icon,
                            "target_amount": g.target_amount,
                            "saved_amount": g.saved_amount,
                            "remaining": remaining,
                            "months_needed": months_needed,
                            "timeline": timeline,
                        }
                    )
                lines.append("Mục tiêu tiết kiệm: " + " | ".join(goal_lines))

            budgets = (
                await session.execute(
                    select(Budget, Category.name)
                    .join(Category, Budget.category_id == Category.id)
                    .where(Budget.user_id == user_id, Budget.period == current_period)
                )
            ).all()
            at_risk = []
            for budget, cat_name in budgets:
                if cat_name in resolved_changes:
                    continue  # already accounted for in the scenario itself
                spent = avg_expense_by_category.get(cat_name, 0)
                if budget.limit_amount and spent / budget.limit_amount >= 0.9:
                    pct = round(spent / budget.limit_amount * 100)
                    at_risk.append(f"{cat_name} (chi TB gần đây {spent:,}đ/tháng, hạn mức {budget.limit_amount:,}đ, {pct}%)")
            if at_risk:
                lines.append(
                    "Cảnh báo — các ngân sách khác (không nằm trong kịch bản) đang gần/vượt hạn mức theo mức "
                    "chi trung bình gần đây: " + ", ".join(at_risk)
                )

            if warnings:
                lines.append("Lưu ý: " + " ".join(warnings))

        artifact = {
            "avg_income": avg_income,
            "avg_expense": avg_total_expense,
            "current_net": current_net,
            "extra_monthly_savings": extra_monthly_savings,
            "new_net": new_net,
            "horizon_months": horizon_months,
            "projections": projections,
        }
        return "\n".join(lines), artifact

    return [simulate_scenario]
