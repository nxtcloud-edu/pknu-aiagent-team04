# nice_meet 웹 서버를 시작하는 파일. API는 routes/에 나눠 만듭니다. 형식은 contract/API.md를 따릅니다.
import os

from flask import Flask
from flask_cors import CORS

import db
from routes.meetings import bp as meetings_bp
from routes.settlements import bp as settlements_bp
from routes.votes import bp as votes_bp


def create_app():
    app = Flask(__name__)

    # 화면 주소만 허용합니다. 비어 있으면 내 PC 개발용 주소만 허용합니다.
    allowed = os.getenv("ALLOWED_ORIGIN", "").strip()
    origins = [allowed] if allowed else [
        r"http://localhost:\d+",
        r"http://127\.0\.0\.1:\d+",
    ]
    CORS(app, origins=origins, allow_headers=["Content-Type", "X-Meeting-Pin"])

    db.init_db()
    app.register_blueprint(meetings_bp)
    app.register_blueprint(votes_bp)
    app.register_blueprint(settlements_bp)
    return app


app = create_app()


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8080"))
    print(f"nice_meet 서버: http://{host}:{port}")
    app.run(host=host, port=port)
