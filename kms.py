# Cài đặt các thư viện cần thiết
# pip install networkx matplotlib

import networkx as nx
import matplotlib.pyplot as plt

# 1. Dữ liệu mẫu từ CDP (dạng các bộ ba: chủ thể, quan hệ, đối tượng)
customer_data_triples =

# 2. Tạo một đồ thị
G = nx.Graph()

# 3. Thêm các cạnh và gán nhãn quan hệ
for head, relation, tail in customer_data_triples:
    G.add_edge(head, tail, label=relation)

# 4. Phân tích đồ thị đơn giản
# Ví dụ: Tìm tất cả các sản phẩm mà "Khách hàng A" đã tương tác
print("Các tương tác của Khách hàng A:")
for neighbor in G.neighbors("Khách hàng A"):
    edge_data = G.get_edge_data("Khách hàng A", neighbor)
    print(f"- {edge_data['label']} '{neighbor}'")

# Ví dụ: Tìm danh mục của "Sản phẩm X"
print("\nThông tin về Sản phẩm X:")
for neighbor in G.neighbors("Sản phẩm X"):
    edge_data = G.get_edge_data("Sản phẩm X", neighbor)
    # Chỉ hiển thị các mối quan hệ không phải là "đã mua"
    if edge_data['label']!= 'đã mua':
        print(f"- {edge_data['label']} '{neighbor}'")

# 5. Trực quan hóa đồ thị (cần môi trường có giao diện đồ họa)
# Đoạn mã này sẽ vẽ đồ thị để bạn có thể thấy các mối quan hệ một cách trực quan.
try:
    pos = nx.spring_layout(G, k=1.5, iterations=20)
    plt.figure(figsize=(12, 8))
    nx.draw(G, pos, with_labels=True, node_color='skyblue', node_size=2500, edge_color='gray', font_size=10)
    edge_labels = nx.get_edge_attributes(G, 'label')
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_color='red')
    plt.title("Đồ thị Tri thức Khách hàng Đơn giản")
    plt.show()
except Exception as e:
    print(f"\nKhông thể vẽ đồ thị: {e}. Cần môi trường có GUI.")