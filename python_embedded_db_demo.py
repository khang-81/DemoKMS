import sqlite3
import os
import time

# --- Định nghĩa tên file DB ---
DB_FILE = "embedded_demo.db"

def cleanup():
    """Hàm dọn dẹp, xóa các file database cũ để chạy demo mới."""
    print("\n--- DỌN DẸP ---")
    files_to_delete = [DB_FILE, f"{DB_FILE}-journal", f"{DB_FILE}-wal", f"{DB_FILE}-shm"]
    for f in files_to_delete:
        if os.path.exists(f):
            os.remove(f)
            print(f"Đã xóa file cũ: {f}")
    print("-----------------\n")

def demo_basic_api():
    """
    DEMO 1: Các API cơ bản (Tương tự Phần 7 trong báo cáo).
    Mô phỏng kiến trúc "In-Process" (Phần 2.1), nơi ứng dụng
    gọi thư viện (sqlite3) trực tiếp.
    """
    print("="*50)
    print(" DEMO 1: API CƠ BẢN (Connection, Cursor, Transaction)")
    print("="*50)
    
    # 1. Kết nối (Connection) - File .db sẽ tự động được tạo
    # Đây là lệnh gọi hàm "In-Process"
    con = sqlite3.connect(DB_FILE)
    print(f"Đã kết nối 'In-Process' tới file: {DB_FILE}")
    
    # 2. Con trỏ (Cursor) - Dùng để thực thi lệnh
    cur = con.cursor()
    
    # 3. Tạo bảng (CREATE TABLE) - Bắt đầu 1 transaction ngầm
    cur.execute("""
    CREATE TABLE tasks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT DEFAULT 'pending'
    )
    """)
    print("Đã tạo bảng 'tasks'")
    
    # 4. Thêm dữ liệu (INSERT)
    tasks = [
        ("Học về Embedded DB", "done"),
        ("Làm demo SQLite", "pending"),
    ]
    cur.executemany("INSERT INTO tasks (title, status) VALUES (?, ?)", tasks)
    print(f"Đã thêm {cur.rowcount} task.")
    
    # 5. Commit Transaction (Lưu thay đổi vĩnh viễn)
    con.commit()
    print("Đã commit transaction (INSERT).")
    
    # 6. Truy vấn dữ liệu (SELECT)
    print("\n--- Các task 'pending' ---")
    res = cur.execute("SELECT title, status FROM tasks WHERE status = 'pending'")
    for row in res.fetchall():
        print(f"[ ] {row[0]} (Status: {row[1]})")
        
    # 7. Cập nhật (UPDATE)
    cur.execute("UPDATE tasks SET status = 'done' WHERE title = 'Làm demo SQLite'")
    con.commit() # Commit mỗi thay đổi
    print(f"\nĐã cập nhật {cur.rowcount} task 'Làm demo SQLite' sang 'done'.")

    # 8. Xóa (DELETE)
    cur.execute("DELETE FROM tasks WHERE status = 'done'")
    con.commit()
    print(f"Đã xóa {cur.rowcount} tasks 'done'.")
    
    # 9. Đóng kết nối
    con.close()
    print("Đã đóng kết nối.")

def demo_batch_optimization():
    """
    DEMO 2: Tối ưu ghi hàng loạt (Tham chiếu Phần 6.1).
    So sánh tốc độ khi không dùng transaction (auto-commit)
    và khi dùng một transaction duy nhất.
    """
    print("\n" + "="*50)
    print(" DEMO 2: TỐI ƯU GHI HÀNG LOẠT (BATCHING)")
    print("="*50)
    
    # Kịch bản 1: Tệ (Commit 1000 lần)
    print("Đang chạy Kịch bản 1: 1000 INSERT (Auto-commit)...")
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    
    start_time = time.time()
    for i in range(1000):
        # Mỗi execute tự động là 1 transaction MỚI nếu không `con.commit()`
        cur.execute("INSERT INTO tasks (title) VALUES (?)", (f"Task {i}",))
        con.commit() # Tương đương `PRAGMA synchronous = FULL` 1000 lần! Rất chậm.
    end_time = time.time()
    print(f"-> Tệ (1000 commits): {end_time - start_time:.4f} giây")
    
    # Kịch bản 2: Tốt (Commit 1 lần)
    print("\nĐang chạy Kịch bản 2: 1000 INSERT (1 Transaction)...")
    start_time = time.time()
    # Bắt đầu transaction một cách tường minh
    cur.execute("BEGIN TRANSACTION")
    for i in range(1000):
        cur.execute("INSERT INTO tasks (title) VALUES (?)", (f"Task {i}",))
    # Chỉ Commit MỘT LẦN duy nhất
    con.commit()
    end_time = time.time()
    print(f"-> Tốt (1 commit): {end_time - start_time:.4f} giây")
    
    con.close()
    print("==> Ghi hàng loạt trong 1 transaction nhanh hơn RẤT NHIỀU.")

def demo_concurrency_simulation():
    """
    DEMO 3: Mô phỏng Tương tranh (Tham chiếu Phần 5).
    So sánh chế độ JOURNAL (cũ) và WAL (mới).
    """
    print("\n" + "="*50)
    print(" DEMO 3: MÔ PHỎNG TƯƠNG TRANH (JOURNAL vs WAL)")
    print("="*50)
    
    # --- Kịch bản 1: Chế độ JOURNAL (Mặc định) ---
    # (Tham chiếu Phần 5.1: Writer chặn Reader và Reader chặn Writer)
    print("\n--- Kịch bản 1: Chế độ JOURNAL (Mặc định) ---")
    
    print("[WRITER] Bắt đầu (yêu cầu khóa EXCLUSIVE)...")
    start_time = time.time()
    
    # Mô phỏng Writer đang làm việc (ghi vào file .db và .db-journal)
    print("[WRITER] ...Đang ghi dữ liệu (khóa toàn bộ file)...")
    time.sleep(2.0) # Giả lập thời gian ghi
    
    # Trong 2 giây này, Reader muốn đọc:
    print("  [READER] ...Muốn đọc (bị BLOCK)...")
    
    # Sau 2 giây, Writer xong:
    print(f"[WRITER] Hoàn tất (thả khóa). (Total: 2.0s)")
    
    # Bây giờ Reader mới được chạy:
    print("  [READER] ...Được phép đọc (sau khi WRITER xong)...")
    time.sleep(0.5) # Giả lập thời gian đọc
    print("  [READER] ...Đọc xong.")
    
    end_time = time.time()
    print(f"==> Tổng thời gian (JOURNAL): {end_time - start_time:.2f} giây. (Tuần tự)")

    # --- Kịch bản 2: Chế độ WAL (Write-Ahead Log) ---
    # (Tham chiếu Phần 5.2: Writer KHÔNG chặn Reader)
    print("\n--- Kịch bản 2: Chế độ WAL (Mô phỏng) ---")
    
    print("[WRITER] Bắt đầu (ghi vào file .wal)...")
    start_time = time.time()
    
    # Writer bắt đầu ghi vào .wal (file .db chính không bị khóa)
    print("[WRITER] ...Đang ghi dữ liệu vào .wal...")
    
    # Đồng thời, Reader muốn đọc:
    print("  [READER] ...Muốn đọc (KHÔNG BỊ BLOCK)...")
    print("  [READER] ...Đang đọc snapshot cũ từ file .db chính...")
    time.sleep(0.5) # Giả lập thời gian đọc (xảy ra song song)
    print("  [READER] ...Đọc xong.")
    
    # Writer vẫn đang ghi (lâu hơn Reader)
    time.sleep(1.5) # Tổng thời gian writer là 2.0s
    print("[WRITER] ...Ghi .wal xong.")
    
    end_time = time.time()
    print(f"==> Tổng thời gian (WAL): {max(2.0, 0.5):.2f} giây. (Song song)")
    print("==> Chế độ WAL cho phép Đọc và Ghi CÙNG LÚC.")


def demo_enable_wal():
    """
    DEMO 4: Kích hoạt chế độ WAL (Tham chiếu Phần 6.1).
    Chạy lệnh PRAGMA để thay đổi cơ chế của file database.
    """
    print("\n" + "="*50)
    print(" DEMO 4: KÍCH HOẠT CHẾ ĐỘ WAL (WRITE-AHEAD LOG)")
    print("="*50)
    
    con = sqlite3.connect(DB_FILE)
    cur = con.cursor()
    
    # 1. Kiểm tra chế độ Journal hiện tại (mặc định thường là 'delete' hoặc 'truncate')
    cur.execute("PRAGMA journal_mode;")
    mode = cur.fetchone()[0]
    print(f"Chế độ Journal hiện tại: {mode.upper()}")
    
    # 2. Bật chế độ WAL
    print("Bật chế độ WAL...")
    cur.execute("PRAGMA journal_mode = WAL;")
    
    # 3. Kiểm tra lại
    cur.execute("PRAGMA journal_mode;")
    mode = cur.fetchone()[0]
    print(f"Chế độ Journal mới: {mode.upper()}")
    
    con.close()
    
    print("\nLần chạy tới, khi kết nối tới file .db này:")
    print(" - Các 'write' sẽ đi vào file .db-wal")
    print(" - Các 'read' sẽ đọc từ .db (trừ khi .wal có dữ liệu mới)")
    print(" - Sẽ có file .db-shm (Shared Memory Index) quản lý việc này.")
    print(" (Hãy kiểm tra thư mục của bạn!)")

if __name__ == "__main__":
    cleanup()
    
    # Chạy Demo 1: API cơ bản
    demo_basic_api()
    
    # Chạy Demo 2: Tối ưu Batching
    demo_batch_optimization()
    
    # Chạy Demo 3: Mô phỏng Tương tranh
    demo_concurrency_simulation()

    # Chạy Demo 4: Bật WAL
    demo_enable_wal()