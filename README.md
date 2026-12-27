# TRONHANH123 – HỆ THỐNG TÌM KIẾM VÀ QUẢN LÝ PHÒNG TRỌ

## 1. Giới thiệu dự án

**Tronhanh123** là hệ thống website hỗ trợ tìm kiếm, đăng tin và quản lý phòng trọ. Dự án hướng đến việc giúp người thuê dễ dàng tìm được phòng phù hợp, đồng thời hỗ trợ chủ trọ đăng tin và quản lý thông tin cho thuê.

Hệ thống được xây dựng với giao diện tiếng Việt, bố cục trực quan và tích hợp các chức năng phân tích dữ liệu, bản đồ GIS và trí tuệ nhân tạo.

## 2. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Frontend | ReactJS, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Cơ sở dữ liệu | PostgreSQL |
| Bản đồ | GIS, dữ liệu OpenStreetMap |
| Trí tuệ nhân tạo | Machine Learning |
| Công cụ phát triển | Visual Studio Code, Git, GitHub, Docker |

## 3. Các chức năng chính

- **Đăng ký và đăng nhập:** Hỗ trợ người dùng tạo tài khoản và đăng nhập hệ thống.
- **Tìm kiếm phòng trọ:** Hiển thị danh sách phòng trọ, hỗ trợ tìm kiếm và lọc thông tin.
- **Đăng tin cho thuê:** Chủ trọ có thể đăng thông tin phòng cho thuê.
- **Quản lý tin đăng:** Hỗ trợ quản lý và kiểm duyệt tin đăng.
- **Lưu tin yêu thích:** Người dùng có thể lưu những phòng trọ quan tâm.
- **Bản đồ GIS:** Hiển thị thông tin phòng trọ và hỗ trợ phân tích vị trí.
- **Dự đoán giá thuê:** Ứng dụng Machine Learning để hỗ trợ dự đoán giá phòng.
- **Thống kê và phân tích:** Cung cấp biểu đồ và thông tin phân tích dữ liệu phòng trọ.
- **Quản trị hệ thống:** Hỗ trợ quản lý tài khoản và nội dung hệ thống.

## 4. Cấu trúc dự án

```text
Tronhanh123/
├── backend/             # API và xử lý nghiệp vụ
│   ├── routers/         # Các API chức năng
│   └── services/        # Các dịch vụ xử lý
├── database/            # Kết nối và thao tác cơ sở dữ liệu
├── frontend/            # Giao diện ReactJS
│   ├── public/
│   └── src/
├── data/                # Dữ liệu phục vụ phân tích
├── models/              # Mô hình Machine Learning
├── pages/               # Các trang chức năng
├── assets/              # Tài nguyên dự án
├── reports/             # Báo cáo và kết quả phân tích
├── test/                # Các chương trình kiểm thử
├── app.py
└── requirements.txt
```

## 5. Hướng dẫn cài đặt và chạy dự án

### Yêu cầu môi trường

- Python
- Node.js và npm
- PostgreSQL
- Docker (nếu sử dụng PostgreSQL qua Docker)
- Visual Studio Code

### Bước 1: Cài đặt thư viện Backend

Mở terminal ở thư mục gốc vừa clone. Tạo môi trường Python cục bộ rồi cài các thư viện:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Tạo cấu hình riêng cho máy đang chạy. Tệp `.env` không được đưa lên Git:

```powershell
Copy-Item .env.example .env
```

Mở `.env` và đặt `DB_PASSWORD` trùng với mật khẩu PostgreSQL của máy. Nếu dùng trợ lý AI, điền `OPENAI_API_KEY` tại đây.

### Bước 2: Khởi động cơ sở dữ liệu

Khởi động PostgreSQL/PostGIS bằng Docker Compose:

```powershell
docker compose up -d database
```

Compose chỉ tạo cơ sở dữ liệu rỗng. Để có đúng tài khoản, tin đăng và nội dung như máy gửi, người nhận cần nhận riêng bản sao lưu PostgreSQL đã loại bỏ dữ liệu nhạy cảm. Không gửi tệp sao lưu lên Git. Chép tệp sao lưu vào thư mục dự án rồi nạp vào container:

```powershell
docker compose cp .\tronhanh123.dump database:/tmp/tronhanh123.dump
docker compose exec database pg_restore -U postgres -d tronhanh123 --clean --if-exists --no-owner --no-privileges /tmp/tronhanh123.dump
```

Người gửi có thể tạo bản sao lưu sau khi đã loại bỏ bình luận thật và thông tin riêng tư:

```powershell
docker compose exec -T database pg_dump -U postgres -Fc -d tronhanh123 -f /tmp/tronhanh123.dump
docker compose cp database:/tmp/tronhanh123.dump .\tronhanh123.dump
```

Các tệp mạng đường bộ `.pkl` dùng cho chỉ đường và vùng tiếp cận cũng cần được gửi riêng hoặc tạo lại từ dữ liệu OSM; chúng không nằm trong Git.

### Bước 3: Chạy Backend

Tại thư mục gốc dự án, mở terminal và chạy:

```powershell
uvicorn backend.main:app --reload
```

Backend mặc định:

```text
http://127.0.0.1:8000
```

Tài liệu API:

```text
http://127.0.0.1:8000/docs
```

### Bước 4: Chạy Frontend

Mở terminal thứ hai:

```powershell
cd frontend
npm ci
npm run dev
```

Truy cập giao diện website tại:

```text
http://localhost:5173
```

### Bộ 5.000 tin cho thuê dùng cho ba môn

Mở **Trung tâm phân tích** trên thanh điều hướng hoặc vào `/du-lieu-thue`. Bộ tham khảo gồm 3.300 tin TP.HCM, 1.000 tin Hà Nội và 700 tin Đà Nẵng, với TP.HCM là thành phố chính. Sau khi đăng nhập, chọn **Minh họa Hà Nội** trong cùng trang để xem bộ dùng giá quy đổi.

Bộ dùng chung lấy giá từ tin rao cho thuê lịch sử. Ngày lấy, số tin bị loại ở mỗi công đoạn và độ bao phủ định vị được ghi trong `data/housing/rentals/source.json`. Mẫu được chọn sau khi lọc giá, diện tích, ngày đăng, tin trùng và ngoại lai đơn giá theo loại hình. Giá chuẩn là **nghìn đồng/m²/tháng**. [Vietnam House Rent Dataset, CC0](https://www.kaggle.com/datasets/vanviethieuanh/vietnam-house-rent-dataset)

| Môn | Quy trình đưa vào web |
|---|---|
| Phân tích và trực quan hóa dữ liệu | Lọc theo thành phố, quận, loại hình và giá. Xem histogram thường/log, boxplot, treemap, xu hướng năm và ma trận tương quan. So sánh đơn giá giữa các quận bằng Kruskal–Wallis và Mann–Whitney có hiệu chỉnh Holm. Kiểm định Pearson và Spearman trên các tọa độ phân biệt. Apriori thử support 5%, 10%, 15%, giới hạn tập mục ở 3 và xếp luật giá theo lift. |
| GIS | Đối chiếu tên đường hoặc phường trong quận lịch sử, sau đó dùng điểm đại diện của quận nếu cần. Tính Haversine tới landmark thành phố và tới cơ sở đại học gần nhất, đếm đại học trong 1 km. Bổ sung khoảng cách tới bệnh viện gần nhất và số trường học, điểm dừng xe buýt, công viên trong 1 km từ OpenStreetMap/PostGIS. Bản đồ đơn giá trung vị chỉ tô ô có ít nhất 10 tin định vị tới cấp đường hoặc phường. K-means phân cụm riêng từng thành phố trên tọa độ và log đơn giá đã chuẩn hóa. |
| Học máy nâng cao | Chia 4.000 tin vào tập huấn luyện ban đầu và 1.000 tin kiểm thử theo nhóm vị trí, với ba thành phố có mặt ở cả hai tập. Isolation Forest học trên tập huấn luyện, lọc các tin bất thường trước khi huấn luyện giá và đánh dấu tin khác biệt trong tập kiểm thử; trang chi tiết cảnh báo thận trọng nếu tin đăng có tổ hợp giá, diện tích và khu vực ít gặp. So sánh mốc trung vị quận, OLS, cây hồi quy, k-NN, XGBoost, LightGBM, CatBoost và Stacking (RidgeCV) bằng MAE, RMSE, R²; chọn tham số và tạo dự báo ngoài mẫu bằng kiểm định chéo 5-Fold theo nhóm vị trí. Đối chiếu GWR cục bộ trên cùng các tin kiểm thử định vị tới cấp đường/phường, chọn số láng giềng bằng 5-Fold. API trả đơn giá, giá tháng và TreeSHAP. Trang chi tiết phòng có Waterfall theo từng tin; Trung tâm phân tích có Summary Plot tổng hợp trên mẫu kiểm thử. |

CSV có mã mẫu, nơi chốn cấp thành phố/quận/phường/đường, loại hình, ngày/năm/tháng, giá tháng, diện tích, đơn giá, cờ tiện ích, tọa độ đại diện, cấp định vị, khoảng cách và số tiện ích. Tiêu đề tự do, số nhà, số điện thoại và danh tính người đăng được loại khỏi dữ liệu công bố. Ranh giới quận theo bản đồ năm 2020. Đường, trường và tiện ích lấy từ OpenStreetMap, nên các địa điểm phản ánh dữ liệu bản đồ hiện có, không khẳng định đúng lịch sử lúc tin đăng. Tin chỉ định vị tới cấp quận không có chỉ số tiện ích cục bộ. [geoBoundaries ADM2, CC BY 3.0 IGO](https://www.geoboundaries.org/api/current/gbOpen/VNM/ADM2/) · [OpenStreetMap, ODbL](https://www.openstreetmap.org/copyright)

#### Chạy lại phần phân tích

Website đọc bốn tệp đã chuẩn bị trong `data/housing/rentals/`. Quy trình chạy lại khi cần cập nhật nguồn yêu cầu sẵn bản trích `data/osm/vietnam-latest.osm.pbf` và Python có `osmium==4.3.2` để xử lý bản đồ. Trên máy này, thư viện có sẵn trong `venv`. Quy trình huấn luyện dùng `.venv` và các thư viện trong `requirements.txt`.

```powershell
.\venv\Scripts\python.exe -m backend.rental_study_data
.\.venv\Scripts\python.exe -m backend.ml_advanced.rental_study
```

Nếu bộ CSV 5.000 tin đã có sẵn và chỉ muốn tính lại tiện ích từ PostGIS rồi huấn luyện lại, chạy lệnh sau thay cho hai lệnh trên.

```powershell
.\.venv\Scripts\python.exe -m backend.ml_advanced.rental_study --refresh-gis
```

Tọa độ đại diện của đường/phường vẫn là xấp xỉ.

Để kiểm tra, mở trang và đổi thành phố, lọc quận, bật lớp cụm GIS, rồi nhập quận, đường, loại hình và diện tích vào tab Học máy. Với diện tích 0, API từ chối đầu vào. Khi tên đường không khớp, dự báo dùng đặc trưng khoảng cách trung vị của các tin trong quận và hiện rõ mức này. Có thể đối chiếu bảng SHAP bằng cách cộng giá nền và các đóng góp trên log đơn giá. Codex hỗ trợ triển khai, đối chiếu barem và kiểm tra kết quả.

### Bật OpenAI cho Trợ lý AI

Tạo khóa API trên [OpenAI Platform](https://platform.openai.com/api-keys) và điền vào file `.env` ở thư mục gốc dự án.

```dotenv
OPENAI_API_KEY=
```

Điền khóa sau dấu `=` và lưu file. Chat sẽ dùng khóa ở lần gửi tin tiếp theo. File `.env` đã được Git bỏ qua. Backend mặc định dùng `gpt-6-luna`. Có thể đặt `OPENAI_SUPPORT_MODEL` để dùng một model khác hỗ trợ Responses API và Structured Outputs.

**Chat với admin** dùng để gửi và nhận phản hồi từ quản trị viên. **Trợ lý AI** có cửa sổ và lịch sử riêng, mở được ngay sau khi đăng nhập.

Khi bật OpenAI, backend gửi tối đa sáu tin gần đây trong cuộc trò chuyện với Trợ lý AI để GPT hiểu ngữ cảnh. Backend che email và số điện thoại nhận diện được trong những tin này. Link phòng do backend tra từ tin đã duyệt. Khi API OpenAI gặp gián đoạn, trợ lý chuyển sang trả lời bằng dữ liệu và hướng dẫn có sẵn.

## 6. Mục tiêu dự án

- Xây dựng hệ thống hỗ trợ tìm kiếm và quản lý phòng trọ.
- Ứng dụng công nghệ Web vào giải quyết nhu cầu thực tế.
- Tích hợp GIS để hỗ trợ tìm kiếm và phân tích vị trí.
- Ứng dụng Machine Learning trong phân tích và dự đoán giá thuê.
- Xây dựng hệ thống có khả năng mở rộng và phát triển thêm chức năng.

## 7. Thông tin dự án

- **Tên dự án:** Tronhanh123
- **Lĩnh vực:** Công nghệ thông tin – Quản lý phòng trọ
- **Ngôn ngữ lập trình:** Python, JavaScript
- **Repository:** https://github.com/dungtan193-cmd/Tronhanh123

---

*Tronhanh123 – Hệ thống tìm kiếm và quản lý phòng trọ.*
