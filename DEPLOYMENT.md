# 網頁部署指南（測試版）

## 重要提醒
目前本專案尚未具備共享持久資料庫、管理員發布班表、師傅專屬班表讀取功能。
**不要上傳真實客戶資料到測試站，也不要將此版本當成正式營運系統。**

## Streamlit Community Cloud 試部署
1. 登入 https://share.streamlit.io/ ，選擇 Create app。
2. Repository 選擇 `yiting9095-max/yunlin-pest-scheduler`（如私人 repo 無法選取，確認 GitHub 授權）。
3. Branch：`main`；Main file path：`app.py`。
4. 在 Advanced settings → Secrets 加入登入設定；**不要把 Secrets 貼進 GitHub**。
5. 部署完成後，先使用測試資料驗證登入與排班。

## 建立密碼雜湊（在自己的電腦執行）
```python
import hashlib, secrets
password = input("輸入密碼：")
salt = secrets.token_bytes(16)
iterations = 600000
digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
print(f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}")
```

Secrets 範例（雜湊請換成自己產生的）：
```toml
[users.admin]
role = "admin"
password_hash = "pbkdf2_sha256$600000$...$..."

[users.tech_a]
role = "tech"
technician = "A"
password_hash = "pbkdf2_sha256$600000$...$..."

[users.tech_b]
role = "tech"
technician = "B"
password_hash = "pbkdf2_sha256$600000$...$..."

[users.tech_c]
role = "tech"
technician = "C"
password_hash = "pbkdf2_sha256$600000$...$..."

[users.tech_d]
role = "tech"
technician = "D"
password_hash = "pbkdf2_sha256$600000$...$..."
```

## 正式上線前必做
- 建立資料庫，儲存排班草稿與已發布版本
- 管理員發布後，師傅端只讀取本人資料，並在資料庫查詢層限制存取
- 加入帳號管理、密碼重設、存取紀錄、備份與權限測試
- 驗證真實交通、週期與客戶時段規則
- 依平台隱私與持久化條件選擇正式部署環境
