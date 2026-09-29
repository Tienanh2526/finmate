"""Chạy backend ở chế độ dev với auto-reload, loại trừ sẵn các thư mục nặng
(.venv, data, frontend) khỏi việc theo dõi file thay đổi.

Dùng file này thay cho `uvicorn src.main:app --reload ...` gõ trực tiếp trên
dòng lệnh, vì truyền các pattern như ".venv/*" qua CLI đang bị lỗi trên máy
này (uvicorn/click hiểu nhầm thành nhiều tham số rời rạc). Ở đây các pattern
được truyền thẳng dưới dạng list Python, không đi qua shell nên không bị lỗi
đó nữa.

Chạy: .\\.venv\\Scripts\\python.exe run_dev.py
"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_excludes=[".venv/*", "data/*", "frontend/*"],
    )
