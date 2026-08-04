# 옵티마 주문관리

약국 직원용 Streamlit 주문·입고 관리 앱입니다.

## 주요 기능

- **통합 검색**: 제품, 브랜드, 업체, 카톡방, 주문번호를 한 번에 검색
- **일반 주문**: 제품·브랜드 검색 후 주문사이트 바로 이동
- **직거래 입고대기**: 오래된 거래일 순으로 미입고·부분입고 확인
- **수량 기반 입고 처리**: 주문수량과 실제 입고수량을 비교해 상태 자동 계산
- **수량 불일치**: 부분 입고와 초과 입고만 자동 분리
- **완료 내역**: 수량이 정확히 일치한 주문만 별도 보관
- **직거래 주문 추가**: 업체별 여러 제품을 한 주문으로 등록
- **업체·제품·주문처 관리**: 관리자 계정에서 추가·수정·사용 중지
- **엑셀 백업**: 데이터베이스 전체를 엑셀 파일로 다운로드

## 처음 포함된 데이터

업로드된 다음 엑셀의 필요한 탭만 정리해 `seed_data`에 넣었습니다.

- `주문사이트 통합 엑셀 사이트 포함.xlsx`의 `제품별 주문처`
- `주문관리.xlsx`의 `직거래업체`, `직거래주문관리`

홈페이지 아이디·비밀번호 탭은 앱과 저장소에 포함하지 않았습니다.

## 중요: GitHub 저장소는 비공개 권장

초기 데이터에는 내부 거래 메모가 포함될 수 있으므로 **Private repository**로 만드는 것을 권장합니다.

## 1. 로컬 실행

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

외부 데이터베이스를 설정하지 않으면 `data/orders.db` SQLite 파일을 사용합니다. 로컬 테스트에는 적합하지만 Streamlit Community Cloud 운영 데이터 저장용으로는 사용하지 마세요.

## 2. Supabase 데이터베이스 연결

운영 기록을 계속 보존하려면 Supabase의 무료 PostgreSQL 프로젝트를 연결하세요.

1. Supabase에서 새 프로젝트를 만듭니다.
2. 프로젝트 상단의 **Connect**를 누릅니다.
3. **Session pooler** 연결 문자열을 복사합니다.
4. 아래와 같이 SQLAlchemy 형식으로 설정합니다.

```toml
database_url = "postgresql+psycopg2://postgres.PROJECT_REF:PASSWORD@aws-0-REGION.pooler.supabase.com:5432/postgres?sslmode=require"
app_password = "직원용 비밀번호"
admin_password = "관리자용 비밀번호"
```

앱이 처음 연결될 때 테이블 생성과 초기 데이터 등록이 자동으로 실행됩니다.

## 3. GitHub 올리기

새 Private repository를 만든 뒤 이 폴더의 파일을 전부 업로드합니다.

```bash
git init
git add .
git commit -m "옵티마 주문관리 앱 초기 버전"
git branch -M main
git remote add origin YOUR_GITHUB_REPOSITORY_URL
git push -u origin main
```

`.streamlit/secrets.toml`은 절대 GitHub에 올리지 마세요. `.gitignore`에 이미 제외되어 있습니다.

## 4. Streamlit Community Cloud 배포

1. Streamlit Community Cloud에 로그인합니다.
2. GitHub 계정을 연결하고 Private repository 접근을 허용합니다.
3. **Create app**에서 저장소와 `app.py`를 선택합니다.
4. **Advanced settings > Secrets**에 아래 내용을 붙여넣습니다.

```toml
database_url = "..."
app_password = "..."
admin_password = "..."
```

5. Deploy를 누릅니다.

## 상태 계산 기준

- 누적 입고 0개: `미입고`
- 0개 초과, 주문수량 미만: `부분입고`
- 주문수량과 동일: `완료`
- 주문수량 초과: `초과입고`

입고할 때마다 별도의 입고 기록이 추가되며 기존 기록을 덮어쓰지 않습니다.

## 초기 데이터 변환 참고

- 엑셀의 `입고확인=True` 행은 주문수량 전체가 입고된 것으로 변환했습니다.
- 전각 숫자·날짜는 일반 숫자·날짜로 정규화했습니다.
- `20206.07`은 원본 메모를 남기고 `2026-07-01`로 임시 변환했습니다.
- 거래일이 원본에 없던 주문은 날짜를 비워 두었습니다.
