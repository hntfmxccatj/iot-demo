FROM python:3.11-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制所有脚本
COPY . .

# 启动所有模拟脚本
CMD ["bash", "start.sh"]
