
import uuid
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes

# ==============================================================================
# PHẦN 1: MÔ PHỎNG HẠ TẦNG (INFRASTRUCTURE SIMULATION)
# ==============================================================================

class KeyManagementService:
    """
    Đại diện cho dịch vụ KMS Backend thực tế.
    """
    def __init__(self):
        self._keys = {}  # { key_id: {'private_key': ..., 'public_key': ...} }
        print("[HẠ TẦNG] Dịch vụ Key Management Service (KMS) đã hoạt động.")

    def create_key(self, customer_id: str) -> str:
        """
        Tạo một khóa bất đối xứng (CMK - Customer Master Key).
        Trả về một định danh duy nhất (key_id) cho khóa đó.
        """
        key_id = f"cmk-{customer_id}-{uuid.uuid4().hex[:8]}"
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._keys[key_id] = {
            'private_key': private_key,
            'public_key': private_key.public_key()
        }
        print(f"[KMS Backend] Đã tạo khóa chính (CMK) với Key ID: {key_id}")
        return key_id

    def get_public_key(self, key_id: str):
        """Cung cấp Public Key một cách công khai và an toàn."""
        key_info = self._keys.get(key_id)
        if key_info:
            print(f"[KMS Backend] Cung cấp Public Key cho Key ID: {key_id}")
            return key_info['public_key']
        return None

    def decrypt(self, key_id: str, ciphertext: bytes) -> bytes:

        key_info = self._keys.get(key_id)
        if not key_info:
            raise PermissionError("Không có quyền truy cập hoặc Key ID không tồn tại.")
        
        private_key = key_info['private_key']
        print(f"[KMS Backend] Đang thực hiện giải mã cho Key ID: {key_id}")
        return private_key.decrypt(
            ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )

# ==============================================================================
# PHẦN 2: TẦNG ỨNG DỤNG (APPLICATION LAYER)
# ==============================================================================

class KMSClient:
    """
    Đại diện cho SDK (Software Development Kit) mà ứng dụng dùng để giao tiếp với KMS.
    """
    def __init__(self, kms_backend: KeyManagementService):
        self._backend = kms_backend

    def get_public_key(self, key_id: str):
        """Yêu cầu public key từ KMS."""
        return self._backend.get_public_key(key_id)

    def decrypt(self, key_id: str, ciphertext: bytes) -> str:
        """Gửi yêu cầu giải mã đến KMS và nhận lại kết quả dạng text."""
        plaintext_bytes = self._backend.decrypt(key_id, ciphertext)
        return plaintext_bytes.decode('utf-8')

def encrypt_with_public_key(public_key, plaintext: str) -> bytes:
    """
    Hàm tiện ích phía client để mã hóa dữ liệu.
        """
    return public_key.encrypt(
        plaintext.encode('utf-8'),
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None
        )
    )

class BizflyChatService:
    """
    Lớp chứa logic nghiệp vụ chính của ứng dụng Chat.
    """
    def __init__(self, kms_client: KMSClient, database, search_engine):
        self.kms = kms_client
        self.db = database
        self.search = search_engine
        self.customer_key_id = None # Sẽ được thiết lập khi khởi tạo cho customer
        print("[ỨNG DỤNG] Dịch vụ Bizfly Chat đã sẵn sàng.")

    def provision_customer(self, customer_id: str, kms_backend: KeyManagementService):
        """Hàm giả lập việc cấp phát tài nguyên cho một khách hàng mới."""
        print(f"\n--- Cấp phát tài nguyên cho khách hàng: {customer_id} ---")
        self.customer_key_id = kms_backend.create_key(customer_id)
        print(f"Đã liên kết khách hàng với Key ID: {self.customer_key_id}")

    def send_message(self, user_id: str, message_content: str):
        """Xử lý luồng gửi tin nhắn hoàn chỉnh."""
        print(f"\n--- Luồng gửi tin nhắn từ User: {user_id} ---")
        # 1. Lấy public key để mã hóa
        public_key = self.kms.get_public_key(self.customer_key_id)
        
        # 2. Mã hóa tin nhắn (thực hiện ở phía ứng dụng)
        encrypted_message = encrypt_with_public_key(public_key, message_content)
        
        # 3. Lưu trữ tin nhắn đã mã hóa
        message_id = self.db.save_message(self.customer_key_id, encrypted_message)
        
        # 4. Index tin nhắn để tìm kiếm (giả định)
        self.search.index_message(message_id, message_content)
        print(f"Đã gửi và lưu trữ an toàn tin nhắn ID: {message_id}")

    def search_and_read_messages(self, search_keyword: str) -> list:
        """Xử lý luồng tìm kiếm và đọc tin nhắn."""
        print(f"\n--- Luồng tìm kiếm và đọc tin nhắn với từ khóa: '{search_keyword}' ---")
        # 1. Tìm kiếm và chỉ lấy về ID
        message_ids = self.search.search_and_get_ids(search_keyword)
        if not message_ids:
            print("Không tìm thấy kết quả nào.")
            return []

        decrypted_messages = []
        # 2. Với mỗi ID, lấy dữ liệu mã hóa và yêu cầu KMS giải mã
        for msg_id in message_ids:
            encrypted_payload = self.db.get_encrypted_message_by_id(msg_id)
            if not encrypted_payload: continue

            key_id = encrypted_payload['key_id']
            ciphertext = encrypted_payload['data']
            
            # 3. Yêu cầu KMS giải mã - Bước quan trọng nhất
            try:
                decrypted_content = self.kms.decrypt(key_id, ciphertext)
                decrypted_messages.append({'id': msg_id, 'content': decrypted_content})
                print(f"Đã giải mã thành công tin nhắn ID: {msg_id}")
            except PermissionError as e:
                print(f"Lỗi bảo mật khi giải mã tin nhắn {msg_id}: {e}")
        
        return decrypted_messages

# Các lớp DB và Search giữ nguyên để tập trung vào luồng bảo mật
class MessageDatabase:
    def __init__(self): self._messages = {}
    def save_message(self, key_id, data):
        msg_id = str(uuid.uuid4())
        self._messages[msg_id] = {'key_id': key_id, 'data': data}
        return msg_id
    def get_encrypted_message_by_id(self, msg_id): return self._messages.get(msg_id)

class SearchService:
    def __init__(self): self._index = {}
    def index_message(self, msg_id, content): self._index[msg_id] = content
    def search_and_get_ids(self, keyword):
        return [id for id, content in self._index.items() if keyword.lower() in content.lower()]

# ==============================================================================
# PHẦN 3: KỊCH BẢN THỰC THI (DEMONSTRATION)
# ==============================================================================
if __name__ == "__main__":
    # GIAI ĐOẠN 1: KHỞI TẠO HỆ THỐNG
    kms_backend_service = KeyManagementService()
    message_database = MessageDatabase()
    search_engine_service = SearchService()
    
    #Khởi tạo và kết nối tới các dịch vụ đó.
    kms_sdk_client = KMSClient(kms_backend_service)
    chat_app = BizflyChatService(kms_sdk_client, message_database, search_engine_service)

    # GIAI ĐOẠN 2: MÔ PHỎNG NGHIỆP VỤ
    # Cấp phát tài nguyên cho một khách hàng mới.
    chat_app.provision_customer("VCCORP_CUSTOMER_003", kms_backend_service)

    # Người dùng bắt đầu gửi tin nhắn.
    chat_app.send_message(user_id="user_A", message_content="Chào bạn, cho tôi hỏi về chính sách bảo hành sản phẩm TV.")
    chat_app.send_message(user_id="user_B", message_content="Sản phẩm TV bên mình có hỗ trợ giao hàng nhanh không?")
    
    # Một người dùng khác tìm kiếm và đọc lại tin nhắn.
    search_results = chat_app.search_and_read_messages(search_keyword="sản phẩm TV")

    # GIAI ĐOẠN 3: HIỂN THỊ KẾT QUẢ
    print("\n======= Result ========")
    if search_results:
        for item in search_results:
            print(f"  - ID: {item['id']}")
            print(f"  - Nội dung: '{item['content']}'")
            print("-" * 40)
    else:
        print("No result.")
    print("======================")
