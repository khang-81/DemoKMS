import time

# --- Hằng số mô phỏng ---
# Mô phỏng độ trễ mạng (WAN) giữa 2 Data Center (tính bằng giây)
# Đây là yếu tố then chốt tạo ra sự khác biệt giữa Sync và Async
NETWORK_LATENCY = 0.5  # 500ms

class DataCenter:
    """
    Lớp mô phỏng một Trung tâm Dữ liệu (Data Center).
    Nó chứa dữ liệu và logic để nhân bản (replicate) dữ liệu.
    """
    def __init__(self, name):
        self.name = name
        self.data = {}  # Kho dữ liệu đơn giản (dùng dict)
        self.peer_dc = None # DC "ngang hàng" hoặc "dự phòng"
        print(f"[{self.name}] đã khởi tạo.")

    def set_peer(self, peer_dc):
        """Kết nối DC này với một DC khác để nhân bản."""
        self.peer_dc = peer_dc
        print(f"[{self.name}] đã kết nối với [{peer_dc.name}].")

    def read_data(self, key):
        """Đọc dữ liệu từ DC này."""
        value = self.data.get(key, (None, None))
        print(f"[{self.name}] ĐỌC: key={key}, value={value[0]}")
        return value[0] # Chỉ trả về giá trị, bỏ qua timestamp

    def status(self):
        """In ra trạng thái dữ liệu hiện tại của DC."""
        print(f"--- Trạng thái của [{self.name}] ---")
        if not self.data:
            print("  (Trống)")
        for key, value in self.data.items():
            print(f"  {key}: {value[0]} (timestamp: {value[1]})")
        print("----------------------------------")

    def receive_replicated_data(self, key, value, timestamp):
        """
        Đây là phương thức quan trọng nhất.
        DC này nhận dữ liệu được nhân bản từ một DC khác.
        Sử dụng logic 'Last Write Wins' (LWW) dựa trên timestamp.
        (Tham chiếu Phần 5.2 trong báo cáo của bạn)
        """
        print(f"[{self.name}] NHẬN REPLICATION: key={key}, value={value}")

        # Kiểm tra xung đột (Conflict Resolution)
        if key in self.data:
            current_timestamp = self.data[key][1]
            if timestamp < current_timestamp:
                # Dữ liệu nhận được cũ hơn -> Hủy bỏ
                print(f"[{self.name}] LWW: Hủy bỏ write (timestamp {timestamp} < {current_timestamp})")
                return

        # Dữ liệu không có, hoặc dữ liệu mới hơn -> Chấp nhận
        self.data[key] = (value, timestamp)
        print(f"[{self.name}] LWW: Chấp nhận write (timestamp {timestamp})")

    # --- Phương thức cho Active-Passive (Async) ---
    def write_data_async(self, key, value):
        """
        Mô phỏng Ghi Bất đồng bộ (Asynchronous Replication).
        (Tham chiếu Phần 4.2 trong báo cáo)
        """
        print(f"\n[{self.name}] CLIENT WRITE (ASYNC): key={key}, value={value}")
        
        # 1. Ghi vào DC này (Leader/Active)
        timestamp = time.time()
        self.data[key] = (value, timestamp)
        print(f"[{self.name}] Đã ghi local.")
        
        # 2. Gửi ACK cho client NGAY LẬP TỨC
        # Client thấy độ trễ rất thấp, không cần chờ DC dự phòng
        print(f"[{self.name}] Gửi ACK cho Client (Rất nhanh!)")
        
        # 3. (Chạy nền) Bắt đầu nhân bản sang DC dự phòng
        if self.peer_dc:
            print(f"[{self.name}] Bắt đầu nhân bản (background) sang [{self.peer_dc.name}]...")
            self._replicate_task(key, value, timestamp)
        
        return True # Trả về cho client

    def _replicate_task(self, key, value, timestamp):
        """Hàm mô phỏng tác vụ nhân bản chạy nền."""
        # 3a. Mô phỏng độ trễ mạng WAN
        time.sleep(NETWORK_LATENCY)
        
        # 3b. Ghi dữ liệu vào DC dự phòng
        if self.peer_dc:
            self.peer_dc.receive_replicated_data(key, value, timestamp)
            print(f"[{self.name}] Nhân bản (background) hoàn tất.")

    # --- Phương thức cho Active-Passive (Sync) ---
    def write_data_sync(self, key, value):
        """
        Mô phỏng Ghi Đồng bộ (Synchronous Replication).
        (Tham chiếu Phần 4.1 trong báo cáo)
        """
        print(f"\n[{self.name}] CLIENT WRITE (SYNC): key={key}, value={value}")
        
        # 1. Ghi vào DC này (Leader/Active)
        timestamp = time.time()
        self.data[key] = (value, timestamp)
        print(f"[{self.name}] Đã ghi local.")

        # 2. Nhân bản sang DC dự phòng và CHỜ ACK
        if self.peer_dc:
            print(f"[{self.name}] Bắt đầu nhân bản (blocking) sang [{self.peer_dc.name}]...")
            
            # 2a. Mô phỏng độ trễ mạng WAN
            time.sleep(NETWORK_LATENCY)
            
            # 2b. Ghi dữ liệu vào DC dự phòng
            self.peer_dc.receive_replicated_data(key, value, timestamp)
            print(f"[{self.name}] Đã nhận ACK từ [{self.peer_dc.name}].")

        # 3. Gửi ACK cho client
        # Client phải chờ RTT (Round-Trip Time) của mạng
        print(f"[{self.name}] Gửi ACK cho Client (Chậm!)")
        return True # Trả về cho client

# --- Hàm chạy các kịch bản Demo ---

def demo_active_passive_async():
    """
    DEMO 1: Kiến trúc Active-Passive với Nhân bản Bất đồng bộ (Async).
    Đây là Usecase phổ biến cho Disaster Recovery (DR).
    Ưu điểm: Client có độ trễ thấp.
    Nhược điểm: Rủi ro mất dữ liệu nếu DC1 sập (RPO > 0).
    """
    print("\n" + "="*50)
    print(" DEMO 1: ACTIVE-PASSIVE (ASYNC - BẤT ĐỒNG BỘ)")
    print("="*50)
    
    dc1_active = DataCenter("DC1-Active")
    dc2_passive = DataCenter("DC2-Passive")
    dc1_active.set_peer(dc2_passive)
    
    # Client ghi dữ liệu vào DC1
    print("--- Client 1 ghi 'user:101' ---")
    start_time = time.time()
    dc1_active.write_data_async("user:101", "Alice")
    end_time = time.time()
    
    print(f"\n*** Client Latency (Async): {end_time - start_time:.4f} giây (Rất nhanh) ***")
    
    # Tại thời điểm này, client đã nhận ACK nhưng DC2 CÓ THỂ chưa nhận được
    print("\n--- Kiểm tra trạng thái ngay lập tức ---")
    dc1_active.status() # DC1 có dữ liệu
    dc2_passive.status() # DC2 có thể chưa có (hoặc đang trên đường)
    
    print("\n(Mô phỏng) RỦI RO: Nếu DC1-Active sập NGAY BÂY GIỜ, dữ liệu 'user:101' sẽ bị mất.")
    print(f"==> Đây là RPO (Recovery Point Objective) > 0")
    
    # Chờ cho tác vụ nền (background) hoàn tất
    print(f"\n--- Chờ {NETWORK_LATENCY} giây cho nhân bản hoàn tất... ---")
    time.sleep(NETWORK_LATENCY + 0.1) # Chờ hơn 1 RTT
    
    print("\n--- Kiểm tra trạng thái sau khi đã hội tụ ---")
    dc1_active.status()
    dc2_passive.status()
    print("==> Dữ liệu đã nhất quán cuối cùng (Eventual Consistency).")


def demo_active_passive_sync():
    """
    DEMO 2: Kiến trúc Active-Passive với Nhân bản Đồng bộ (Sync).
    Ưu điểm: Đảm bảo không mất dữ liệu (RPO = 0).
    Nhược điểm: Độ trễ client rất cao.
    """
    print("\n" + "="*50)
    print(" DEMO 2: ACTIVE-PASSIVE (SYNC - ĐỒNG BỘ)")
    print("="*50)
    
    dc1_active = DataCenter("DC1-Active")
    dc2_passive = DataCenter("DC2-Passive")
    dc1_active.set_peer(dc2_passive)
    
    # Client ghi dữ liệu vào DC1
    print("--- Client 1 ghi 'user:202' ---")
    start_time = time.time()
    dc1_active.write_data_sync("user:202", "Bob")
    end_time = time.time()
    
    print(f"\n*** Client Latency (Sync): {end_time - start_time:.4f} giây (Rất chậm, > {NETWORK_LATENCY}s) ***")
    
    # Tại thời điểm này, client đã nhận ACK, nghĩa là CẢ 2 DC đã có dữ liệu
    print("\n--- Kiểm tra trạng thái ngay lập tức ---")
    dc1_active.status()
    dc2_passive.status()
    
    print("\n(Mô phỏng) LỢI ÍCH: Nếu DC1-Active sập NGAY BÂY GIỜ, dữ liệu 'user:202' vẫn an toàn ở DC2.")
    print(f"==> Đây là RPO (Recovery Point Objective) = 0 (Nhất quán Mạnh).")

def demo_active_active_lww():
    """
    DEMO 3: Kiến trúc Active-Active với giải quyết xung đột LWW.
    Thách thức lớn nhất: Xử lý xung đột khi 2 client ghi vào 2 DC cùng lúc.
    (Tham chiếu Phần 3.3 và 5.2 trong báo cáo)
    """
    print("\n" + "="*50)
    print(" DEMO 3: ACTIVE-ACTIVE (ASYNC + LAST WRITE WINS)")
    print("="*50)
    
    dc_a = DataCenter("DC-A")
    dc_b = DataCenter("DC-B")
    
    # Thiết lập nhân bản 2 chiều
    dc_a.set_peer(dc_b)
    dc_b.set_peer(dc_a)
    
    print("\n--- Xung đột Xảy ra! (Hai client ghi cùng lúc) ---")
    
    # 1. Client 1 ghi vào DC-A
    ts1 = time.time()
    print(f"\n(T1) Client 1 -> [DC-A]: Ghi 'config'='v1' @ {ts1}")
    dc_a.write_data_async("config", "v1") # Dùng Async cho Active-Active
    
    # 2. Mô phỏng Client 2 ghi vào DC-B *gần như cùng lúc* nhưng *sau một chút*
    time.sleep(0.1) # Trễ một chút
    ts2 = time.time()
    print(f"\n(T2) Client 2 -> [DC-B]: Ghi 'config'='v2' @ {ts2}")
    dc_b.write_data_async("config", "v2") # Dùng Async
    
    print(f"\n(T1: {ts1:.4f} < T2: {ts2:.4f}). 'v2' là 'Last Write' (Ghi cuối cùng).")

    print("\n--- Trạng thái TỨC THỜI (Trước khi hội tụ) ---")
    print("==> Dữ liệu đang bị mâu thuẫn (Inconsistent)!")
    dc_a.status() # DC-A có 'v1'
    dc_b.status() # DC-B có 'v2'
    
    # Chờ cho CẢ HAI nhân bản (async) hoàn tất
    print(f"\n--- Chờ {NETWORK_LATENCY + 0.1} giây cho cả 2 nhân bản (A->B và B->A) hoàn tất... ---")
    time.sleep(NETWORK_LATENCY + 0.1)
    
    print("\n--- Trạng thái CUỐI CÙNG (Sau khi hội tụ) ---")
    print("==> Nhờ LWW, cả 2 DC đều hội tụ về giá trị 'v2' (mới nhất).")
    dc_a.status() # DC-A nhận được 'v2' từ DC-B và ghi đè
    dc_b.status() # DC-B nhận được 'v1' từ DC-A và hủy bỏ (vì cũ hơn)
    print("==> Hệ thống đạt Nhất quán Cuối cùng (Eventual Consistency).")


if __name__ == "__main__":
    # Chạy kịch bản 1: Active-Passive (Async)
    demo_active_passive_async()
    
    # Chạy kịch bản 2: Active-Passive (Sync)
    demo_active_passive_sync()
    
    # Chạy kịch bản 3: Active-Active (LWW)
    demo_active_active_lww()