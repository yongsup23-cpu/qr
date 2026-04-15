# 교육 출석 관리 - GitHub + Render 배포용

이 폴더는 Render에 바로 올릴 수 있게 준비된 버전입니다.

## 폴더 구성
- app.py : 메인 프로그램
- attendance.db : 기존 데이터 파일
- requirements.txt : 필요한 라이브러리 목록
- render.yaml : Render가 읽는 설정 파일
- .gitignore : 불필요한 파일 제외

## 진짜 아주 쉽게 하는 순서

### 1) GitHub 가입
1. GitHub 사이트에 들어갑니다.
2. 회원가입을 합니다.
3. 로그인합니다.

### 2) 새 저장소 만들기
1. 오른쪽 위 + 버튼 클릭
2. New repository 클릭
3. 이름을 `attendance-app` 으로 적기
4. Public 또는 Private 선택
5. Create repository 클릭

### 3) 파일 올리기
1. 방금 만든 저장소 화면에서 `uploading an existing file` 클릭
2. 이 폴더 안 파일을 전부 끌어다 놓기
   - app.py
   - attendance.db
   - requirements.txt
   - render.yaml
   - .gitignore
3. 아래 Commit changes 클릭

### 4) Render 가입
1. Render 사이트에 들어갑니다.
2. GitHub 계정으로 로그인합니다.
3. GitHub 연결 허용을 눌러줍니다.

### 5) Render로 배포
1. Render에서 `New +` 클릭
2. `Blueprint` 클릭
3. GitHub 저장소 `attendance-app` 선택
4. 연결되면 Render가 `render.yaml` 을 읽습니다.
5. Create Blueprint 클릭
6. 조금 기다리면 주소가 생깁니다.
   - 예: `https://attendance-app.onrender.com`

### 6) 끝
이제 그 주소를 열면 누구나 접속할 수 있습니다.
QR도 그 웹주소 기준으로 만들어집니다.

## 아주 중요한 것
이 앱은 SQLite 파일(`attendance.db`)에 저장합니다.
그래서 Render에서 디스크가 꼭 있어야 저장이 유지됩니다.
이 파일은 이미 `render.yaml` 에 디스크 설정이 들어 있습니다.

## 첫 실행 후 확인
1. 메인 화면 열기
2. 교육생 목록 보이는지 확인
3. 휴대폰으로 QR 찍기
4. 다른 사람 휴대폰에서도 열리는지 확인
5. 출석 완료되면 성공

## 잘 안 되면 체크
- GitHub에 파일 5개가 다 올라갔는지 보기
- Render 배포 로그에 빨간 글씨 없는지 보기
- 주소가 `https://` 로 시작하는지 보기
- Render Free는 첫 접속 때 조금 느릴 수 있음

## 더 안전하게 쓰려면
- 관리자 비밀번호 기능 추가
- 교육별 여러 세션 생성 기능 추가
- 이름 검색 기능 추가
- 중복등록 방지 기능 추가
