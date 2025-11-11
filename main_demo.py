# main_demo.py
# Cần cài đặt: pip install cryptography

import os
import base64
import uuid
from datetime import datetime

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.backends import default_backend

print("Khởi tạo mã demo cho hệ thống chat bảo mật...")

# ==============================================================================
# PHẦN 1: MÔ PHỎNG CÁC DỊCH VỤ VÀ CƠ SỞ HẠ TẦNG
# ==============================================================================

class MockKMS:
    """
    Giả lập một Key Management Service (KMS) đơn giản.
    Trong thực tế, đây sẽ là một dịch vụ như AWS KMS.
    Mục đích là để minh họa mẫu mã hóa bao thư (envelope encryption).
    """
    def __init__(self):
        # Khóa chủ (master key) này sẽ không bao giờ rời khỏi KMS.
        # Nó được dùng để mã hóa/giải mã các khóa dữ liệu (data keys).
        self._master_key = os.urandom(32)  # Một khóa AES 256-bit đơn giản để giả lập
        print("-> MockKMS đã được khởi tạo với một khóa chủ.")

    def encrypt(self, data_key: bytes) -> bytes:
        """Mã hóa một khóa dữ liệu (ví dụ: private key của người dùng) bằng khóa chủ."""
        print("-> Nhận yêu cầu mã hóa khóa dữ liệu.")
        # Giả lập đơn giản: XOR dữ liệu với khóa chủ.
        # Trong thực tế, sẽ sử dụng các thuật toán mã hóa đối xứng mạnh như AES-GCM.
        encrypted_key = bytes([a ^ b for a, b in zip(data_key, self._master_key * (len(data_key) // 32 + 1))])
        return base64.b64encode(encrypted_key)

    def decrypt(self, encrypted_data_key: bytes) -> bytes:
        """Giải mã một khóa dữ liệu đã được mã hóa bằng khóa chủ."""
        print("-> Nhận yêu cầu giải mã khóa dữ liệu.")
        encrypted_key = base64.b64decode(encrypted_data_key)
        # Giả lập giải mã bằng XOR
        decrypted_key = bytes([a ^ b for a, b in zip(encrypted_key, self._master_key * (len(encrypted_key) // 32 + 1))])
        return decrypted_key

class SensitiveServingLayer:
    """
    Mô phỏng Sensitive Serving Layer.
    Chịu trách nhiệm cho tất cả các hoạt động mật mã.
    """
    def __init__(self, kms: MockKMS):
        self.kms = kms
        print("-> Dịch vụ đã sẵn sàng.")

    def generate_user_keys(self) -> dict:
        """Tạo cặp khóa RSA cho người dùng và mã hóa khóa riêng tư."""
        print("-> Bắt đầu tạo cặp khóa RSA 2048-bit.")
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        public_key = private_key.public_key()

        # Chuyển đổi khóa sang định dạng PEM để lưu trữ
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )

        print("-> Gửi khóa riêng tư (private key) đến KMS để mã hóa.")
        encrypted_private_key_blob = self.kms.encrypt(private_pem)

        return {
            "public_key": public_pem.decode('utf-8'),
            "encrypted_private_key": encrypted_private_key_blob.decode('utf-8')
        }

    def encrypt_message(self, plaintext: str, public_key_pem: str) -> str:
        """Mã hóa tin nhắn bằng khóa công khai của người nhận."""
        print(f"-> Mã hóa tin nhắn: '{plaintext[:20]}...'")
        public_key = serialization.load_pem_public_key(
            public_key_pem.encode('utf-8'),
            backend=default_backend()
        )
        ciphertext = public_key.encrypt(
            plaintext.encode('utf-8'),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        return base64.b64encode(ciphertext).decode('utf-8')

    def decrypt_message(self, ciphertext: str, encrypted_private_key: str) -> str:
        """Giải mã tin nhắn."""
        print("-> Nhận yêu cầu giải mã tin nhắn.")
        print("-> Gửi khóa riêng tư đã mã hóa đến KMS để giải mã.")
        
        decrypted_private_pem = self.kms.decrypt(encrypted_private_key.encode('utf-8'))
        
        print("-> Đã nhận lại khóa riêng tư dạng plaintext từ KMS. Tiến hành giải mã tin nhắn.")
        private_key = serialization.load_pem_private_key(
            decrypted_private_pem,
            password=None,
            backend=default_backend()
        )
        
        plaintext_bytes = private_key.decrypt(
            base64.b64decode(ciphertext.encode('utf-8')),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        
        # Khóa riêng tư plaintext (decrypted_private_pem) sẽ bị hủy khi hàm kết thúc (biến cục bộ).
        print("-> Giải mã thành công.")
        return plaintext_bytes.decode('utf-8')

class Databases:
    """Giả lập các cơ sở dữ liệu bằng dictionary trong bộ nhớ."""
    def __init__(self):
        self.users = {}  # Giả lập collection 'users'
        self.messages = {} # Giả lập MessageDB (lưu tin nhắn đã mã hóa)
        self.partner_db = {} # Giả lập PartnerDB (lưu tin nhắn đã giải mã)
        print("-> Các cơ sở dữ liệu trong bộ nhớ đã được khởi tạo.")

class ElasticsearchMock:
    """Giả lập Elasticsearch cho việc tìm kiếm."""
    def __init__(self):
        self.index = {}
        print("-> Mock Elasticsearch đã sẵn sàng.")

    def index_document(self, doc_id: str, document: dict):
        print(f"-> Lập chỉ mục cho tài liệu ID: {doc_id}")
        self.index[doc_id] = document

    def search(self, query: str) -> list:
        """Thực hiện tìm kiếm toàn văn đơn giản và trả về ID."""
        print(f"-> Thực hiện tìm kiếm với truy vấn: '{query}'")
        results =
        for doc_id, document in self.index.items():
            if query.lower() in document.get('content', '').lower():
                results.append({"message_id": doc_id})
        return results

# ==============================================================================
# PHẦN 2: MÔ PHỎNG CÁC MICROSERVICE LOGIC NGHIỆP VỤ
# ==============================================================================

class BizflyChatService:
    """
    Mô phỏng Bizfly Chat Service.
    Đây là API Gateway/BFF chính của hệ thống.
    """
    def __init__(self, sensitive_layer: SensitiveServingLayer, db: Databases, search_engine: ElasticsearchMock):
        self.sensitive_layer = sensitive_layer
        self.db = db
        self.search_engine = search_engine
        print("-> Dịch vụ đã sẵn sàng.")

    def register_user(self, username: str) -> str:
        """Luồng đăng ký người dùng và tạo khóa."""
        print(f"\n Bắt đầu đăng ký cho người dùng '{username}'...")
        if username in self.db.users:
            raise ValueError("Người dùng đã tồn tại")
        
        print(f" Gọi đến SensitiveLayer để tạo khóa cho '{username}'.")
        keys = self.sensitive_layer.generate_user_keys()
        
        user_id = str(uuid.uuid4())
        self.db.users[username] = {
            "user_id": user_id,
            "public_key": keys["public_key"],
            "encrypted_private_key": keys["encrypted_private_key"]
        }
        print(f" Đã đăng ký thành công '{username}' với ID: {user_id}")
        return username

    def send_message(self, sender_username: str, recipient_username: str, message_content: str) -> str:
        """Luồng gửi tin nhắn đã mã hóa."""
        print(f"\n '{sender_username}' đang gửi tin nhắn đến '{recipient_username}'...")
        
        sender = self.db.users.get(sender_username)
        recipient = self.db.users.get(recipient_username)
        if not sender or not recipient:
            raise ValueError("Người gửi hoặc người nhận không tồn tại.")

        print(f" Lấy khóa công khai của '{recipient_username}'.")
        recipient_public_key = recipient['public_key']
        
        print(" Gọi đến SensitiveLayer để mã hóa tin nhắn.")
        ciphertext = self.sensitive_layer.encrypt_message(message_content, recipient_public_key)
        
        message_id = str(uuid.uuid4())
        self.db.messages[message_id] = {
            "sender": sender_username,
            "recipient": recipient_username,
            "ciphertext": ciphertext,
            "timestamp": datetime.utcnow().isoformat(),
            "processed_for_search": False
        }
        print(f" Đã lưu tin nhắn đã mã hóa vào MessageDB với ID: {message_id}")
        # Trong thực tế, tin nhắn này sẽ được đẩy đến client của người nhận qua WebSocket.
        return message_id

    def search_messages(self, username: str, query: str) -> list:
        """Luồng tìm kiếm tin nhắn."""
        print(f"\n Người dùng '{username}' đang tìm kiếm với truy vấn: '{query}'...")
        # Giả sử có logic phân quyền để đảm bảo người dùng chỉ tìm kiếm được tin nhắn của mình.
        # Ở đây, chúng ta bỏ qua logic đó để đơn giản hóa.
        results = self.search_engine.search(query)
        print(f" Elasticsearch trả về {len(results)} kết quả.")
        return results

class DecryptSchedulerSync:
    """
    Mô phỏng worker chạy nền để giải mã và đồng bộ.
    """
    def __init__(self, sensitive_layer: SensitiveServingLayer, db: Databases, search_engine: ElasticsearchMock):
        self.sensitive_layer = sensitive_layer
        self.db = db
        self.search_engine = search_engine
        print("-> Worker đã sẵn sàng.")

    def run_sync_job(self):
        """
        Chạy tác vụ đồng bộ.
        Trong thực tế, đây sẽ là một Celery task được kích hoạt định kỳ (ví dụ: mỗi phút).
        """
        print("\n Bắt đầu tác vụ đồng bộ định kỳ...")
        
        # 1. Lấy các tin nhắn chưa được xử lý từ MessageDB
        messages_to_process = {
            msg_id: msg for msg_id, msg in self.db.messages.items() if not msg.get('processed_for_search')
        }
        
        if not messages_to_process:
            print(" Không có tin nhắn mới để xử lý.")
            return

        print(f" Tìm thấy {len(messages_to_process)} tin nhắn mới cần giải mã và lập chỉ mục.")

        for msg_id, msg_data in messages_to_process.items():
            print(f" Đang xử lý tin nhắn ID: {msg_id}")
            
            # 2. Lấy thông tin cần thiết để giải mã
            recipient_username = msg_data['recipient']
            recipient = self.db.users.get(recipient_username)
            if not recipient:
                print(f" Lỗi: Không tìm thấy người nhận '{recipient_username}'. Bỏ qua tin nhắn.")
                continue
            
            encrypted_private_key = recipient['encrypted_private_key']
            ciphertext = msg_data['ciphertext']

            # 3. Gọi SensitiveLayer để giải mã
            try:
                plaintext = self.sensitive_layer.decrypt_message(ciphertext, encrypted_private_key)
                
                # 4. Lưu vào PartnerDB
                self.db.partner_db[msg_id] = {
                    "sender": msg_data['sender'],
                    "recipient": msg_data['recipient'],
                    "content": plaintext,
                    "timestamp": msg_data['timestamp']
                }
                print(f" Đã lưu tin nhắn plaintext vào PartnerDB.")

                # 5. Đồng bộ sang Elasticsearch (Realtime Sync)
                # Trong thực tế, đây có thể là một luồng CDC từ PartnerDB.
                self.search_engine.index_document(msg_id, self.db.partner_db[msg_id])

                # 6. Đánh dấu tin nhắn đã được xử lý
                self.db.messages[msg_id]['processed_for_search'] = True
                print(f" Xử lý thành công tin nhắn ID: {msg_id}")

            except Exception as e:
                print(f" Lỗi khi giải mã tin nhắn {msg_id}: {e}")
        
        print(" Tác vụ đồng bộ hoàn tất.")

# ==============================================================================
# PHẦN 3: KỊCH BẢN DEMO
# ==============================================================================

def run_demo():
    """Hàm chính để chạy toàn bộ kịch bản demo."""
    
    print("==========================================================")
    print("BẮT ĐẦU KỊCH BẢN DEMO HỆ THỐNG CHAT")
    print("==========================================================")

    # --- Khởi tạo hệ thống ---
    print("\n--- Bước 0: Khởi tạo các thành phần hệ thống ---")
    kms = MockKMS()
    sensitive_layer = SensitiveServingLayer(kms)
    databases = Databases()
    search_engine = ElasticsearchMock()
    chat_service = BizflyChatService(sensitive_layer, databases, search_engine)
    scheduler = DecryptSchedulerSync(sensitive_layer, databases, search_engine)
    print("--- Hệ thống đã khởi tạo thành công ---\n")

    # --- Luồng 1: Đăng ký người dùng ---
    print("--- Bước 1: Đăng ký hai người dùng: Alice và Bob ---")
    alice_username = chat_service.register_user("Alice")
    bob_username = chat_service.register_user("Bob")
    
    print("\n*** Trạng thái DB người dùng sau khi đăng ký: ***")
    print(databases.users)
    print("--------------------------------------------------\n")

    # --- Luồng 2: Gửi tin nhắn ---
    print("--- Bước 2: Alice gửi một tin nhắn bí mật cho Bob ---")
    msg1_content = "Chào Bob, đây là tin nhắn bí mật của chúng ta."
    msg1_id = chat_service.send_message(alice_username, bob_username, msg1_content)

    print("\n--- Bước 3: Bob gửi lại một tin nhắn cho Alice ---")
    msg2_content = "Chào Alice, tôi đã nhận được. Kế hoạch vẫn như cũ."
    msg2_id = chat_service.send_message(bob_username, alice_username, msg2_content)

    print("\n*** Trạng thái MessageDB (chỉ chứa ciphertext): ***")
    print(databases.messages)
    print("--------------------------------------------------\n")

    # --- Luồng 3: Tìm kiếm (trước khi đồng bộ) ---
    print("--- Bước 4: Alice thử tìm kiếm tin nhắn trước khi scheduler chạy ---")
    search_results_before = chat_service.search_messages(alice_username, "kế hoạch")
    print(f"Kết quả tìm kiếm cho 'kế hoạch': {search_results_before}")
    print("Lưu ý: Kết quả rỗng vì tin nhắn chưa được giải mã và lập chỉ mục.\n")

    # --- Luồng 4: Worker chạy nền giải mã và đồng bộ ---
    print("--- Bước 5: Kích hoạt tác vụ của Scheduler để giải mã và đồng bộ ---")
    scheduler.run_sync_job()

    print("\n*** Trạng thái PartnerDB (chứa plaintext sau khi giải mã): ***")
    print(databases.partner_db)
    print("\n*** Trạng thái chỉ mục của Elasticsearch: ***")
    print(search_engine.index)
    print("--------------------------------------------------\n")

    # --- Luồng 5: Tìm kiếm (sau khi đồng bộ) ---
    print("--- Bước 6: Alice thực hiện lại việc tìm kiếm ---")
    search_results_after = chat_service.search_messages(alice_username, "kế hoạch")
    print(f"Kết quả tìm kiếm cho 'kế hoạch': {search_results_after}")
    print(f"Xác minh: ID tin nhắn tìm thấy ({search_results_after['message_id']}) khớp với ID tin nhắn đã gửi ({msg2_id}).\n")

    print("==========================================================")
    print("KỊCH BẢN DEMO HOÀN TẤT")
    print("==========================================================")


if __name__ == "__main__":
    run_demo()
