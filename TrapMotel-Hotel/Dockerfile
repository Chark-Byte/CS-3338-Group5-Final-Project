FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
	libsdl2-2.0-0 \
	libsdl2-image-2.0-0 \
	libsdl2-mixer-2.0-0 \
	libsdl2-ttf-2.0-0 \
	libgl1 \
	libx11-6 \
	libxext6 \
	libxrender1 \
	libxrandr2 \
	libxcursor1 \
	libxinerama1 \
	libxi6 \
	libxxf86vm1 \
	&& rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "--version"]
