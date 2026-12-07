"""
Gemini AI 기반 네이버 클립 4컷 슬라이드 기획 & 30초 나레이션 대본 자동 생성기
- 블로그 본문 텍스트를 분석하여 data.json 규격의 4컷 슬라이드 데이터와 슬라이드별 나레이션 대본을 한 번에 생성
"""

import os
import time
import json
import urllib.request
import urllib.parse
from datetime import datetime
from io import BytesIO
from typing import List, Dict, Optional, Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from pydantic import BaseModel, Field
import requests
from PIL import Image
from google import genai
from google.genai import types


INDUSTRIAL_STOCK_LIBRARY: Dict[str, List[str]] = {
    "edge_iot": [
        "https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1563770660941-20978e870e26?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1550751827-4bd374c3f58b?auto=format&fit=crop&w=1200&q=80",
    ],
    "cloud_server": [
        "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1544197150-b99a580bb7a8?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=1200&q=80",
    ],
    "safety_control": [
        "https://images.unsplash.com/photo-1581092918056-0c4c3acd3789?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1581092580497-e0d23cbdf1dc?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1581092160607-ee22621dd758?auto=format&fit=crop&w=1200&q=80",
    ],
    "digital_twin": [
        "https://images.unsplash.com/photo-1581092160607-ee22621dd758?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1504384308090-c894fdcc538d?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?auto=format&fit=crop&w=1200&q=80",
    ],
    "automation_robot": [
        "https://images.unsplash.com/photo-1581091226825-a6a2a5aee158?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1485827404703-89b55fcc595e?auto=format&fit=crop&w=1200&q=80",
    ],
    "control_dashboard": [
        "https://images.unsplash.com/photo-1551288049-bebda4e38f71?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1504868584819-f8e8b4b6d7e3?auto=format&fit=crop&w=1200&q=80",
    ],
    "pcb_circuit": [
        "https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1550751827-4bd374c3f58b?auto=format&fit=crop&w=1200&q=80",
    ],
    "factory_plant": [
        "https://images.unsplash.com/photo-1581092580497-e0d23cbdf1dc?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1563986768609-322da13575f3?auto=format&fit=crop&w=1200&q=80",
    ],
    "engineering_team": [
        "https://images.unsplash.com/photo-1531482615713-2afd69097998?auto=format&fit=crop&w=1200&q=80",
        "https://images.unsplash.com/photo-1522071820081-009f0129c71c?auto=format&fit=crop&w=1200&q=80",
    ],
}


def detect_industrial_category(context_text: str) -> str:
    text = (context_text or "").lower()
    if any(k in text for k in ["비상", "정지", "이상", "골든타임", "위험", "파손", "중단", "안전", "감지", "emergency", "stop"]):
        return "safety_control"
    if any(k in text for k in ["클라우드", "아키텍처", "분업", "서버", "네트워크", "전송", "대역폭", "cloud", "server"]):
        return "cloud_server"
    if any(k in text for k in ["엣지", "즉시 계산", "현장 처리", "게이트웨이", "센서", "연산", "edge", "iot"]):
        return "edge_iot"
    if any(k in text for k in ["트윈", "시뮬레이션", "가상", "디지털", "twin", "simulation"]):
        return "digital_twin"
    if any(k in text for k in ["로봇", "자동화", "컨베이어", "공정", "조립", "robot", "automation"]):
        return "automation_robot"
    if any(k in text for k in ["모니터", "데이터", "대시보드", "관제", "mes", "erp", "분석", "dashboard"]):
        return "control_dashboard"
    if any(k in text for k in ["회로", "기판", "반도체", "pcb", "전자", "circuit"]):
        return "pcb_circuit"
    if any(k in text for k in ["팀", "컨설팅", "지원사업", "선정", "회의", "전략", "정부", "상담"]):
        return "engineering_team"
    return "factory_plant"


def fetch_smart_stock_photo(
    context_text: str,
    output_path: str,
    width: int = 970,
    height: int = 600,
    seed_idx: int = 0,
    used_urls: Optional[set] = None
) -> str:
    """
    초고화질 실사 산업/제조 스톡 사진(Unsplash 정품)을 슬라이드 제목/내용에 맞춰 매칭 및 저장합니다.
    슬라이드 간 사진 중복을 원천 방지합니다.
    """
    cat = detect_industrial_category(context_text)
    candidates = list(INDUSTRIAL_STOCK_LIBRARY.get(cat, INDUSTRIAL_STOCK_LIBRARY["factory_plant"]))

    # 모든 카테고리의 전체 풀을 후순위로 연결하여 중복 절대 방지
    for other_cat, other_urls in INDUSTRIAL_STOCK_LIBRARY.items():
        if other_cat != cat:
            for u in other_urls:
                if u not in candidates:
                    candidates.append(u)

    chosen_url = candidates[seed_idx % len(candidates)]
    if used_urls is not None:
        for idx_offset in range(len(candidates)):
            cand = candidates[(seed_idx + idx_offset) % len(candidates)]
            if cand not in used_urls:
                chosen_url = cand
                break
        used_urls.add(chosen_url)

    try:
        resp = requests.get(chosen_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        if resp.status_code == 200 and len(resp.content) > 10000:
            img = Image.open(BytesIO(resp.content)).convert("RGB")
            target_ratio = width / height
            orig_ratio = img.width / img.height
            if orig_ratio > target_ratio:
                new_w = int(img.height * target_ratio)
                off = (img.width - new_w) // 2
                img = img.crop((off, 0, off + new_w, img.height))
            else:
                new_h = int(img.width / target_ratio)
                off = (img.height - new_h) // 2
                img = img.crop((0, off, img.width, off + new_h))
            img = img.resize((width, height), Image.Resampling.LANCZOS)
            os.makedirs(os.path.dirname(output_path) or "images", exist_ok=True)
            img.save(output_path, "JPEG", quality=92)
            return output_path
    except Exception as e:
        print(f"Stock fetch error ({cat}): {e}")

    return output_path


def generate_ai_image(
    prompt: str,
    width: int = 970,
    height: int = 600,
    output_path: Optional[str] = None
) -> str:
    """
    기존 함수 호환용 래퍼: 외부 저품질 AI(402 에러) 대신 검증된 고화질 실사 스톡 사진을 즉시 매칭합니다.
    """
    os.makedirs("images", exist_ok=True)
    if not output_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
        output_path = f"images/stock_gen_{ts}.jpg"
    seed = int(time.time()) % 10
    return fetch_smart_stock_photo(prompt, output_path, width=width, height=height, seed_idx=seed)


def _normalize_text(text: str) -> str:
    """AI 응답에 포함된 리터럴 이스케이프 줄바꿈(\\n)을 실제 개행 문자로 정규화합니다."""
    if not text:
        return text
    return text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\\n", "\n")


class Slide1Spec(BaseModel):
    badge: str = Field(description="상단 배지 텍스트 (예: [30초 스마트공장 지식])")
    title: str = Field(description="강렬한 후킹 메인 타이틀 (2줄 이내, 줄당 14자 이내, 역슬래시 줄바꿈 기호(\\n) 문자열은 절대 넣지 말고 일반 텍스트로 작성)")
    subtitle: str = Field(description="서브 타이틀 (22자 이내)")
    card_badge: str = Field(description="하단 카드 배지 (예: [ 핵심 체크 ])")
    bullets: List[List[str]] = Field(
        description="4개의 불릿 리스트. 각 항목은 ['▶ ', '핵심 문장(22자 이내)'] 또는 ['• ', '핵심 문장'] 형식의 2원소 리스트"
    )
    cta: str = Field(description="하단 유도 문구 (예: ▼ 30초 만에 핵심 개념 완벽 정리 시작)")
    narration: str = Field(description="1번 슬라이드가 나오는 동안 읽을 나레이션 대본 (약 7~9초 분량, 60~80자 내외)")
    image_prompt: str = Field(
        default="Photorealistic vertical cinematic shot of modern smart factory with robotic arms, blue ambient lighting, 8k",
        description="1번 슬라이드 주제와 대본에 어울리는 9:16 세로 인물 또는 현장 장면 이미지 생성용 상세 영문 프롬프트"
    )


class StandardSlideSpec(BaseModel):
    badge: str = Field(description="상단 배지 (예: [핵심 개념], [현장 실무 사례], [실무 팁])")
    title: str = Field(description="슬라이드 핵심 제목 (18자 이내)")
    subtitle: str = Field(description="부제목 또는 영문/보조 설명 (26자 이내)")
    highlight_color: List[int] = Field(description="강조 RGB 색상 배열 3원소 (예: [56, 189, 248], [52, 211, 153], [251, 191, 36])")
    card_badge: str = Field(description="하단 카드 소제목 배지 (예: [ 핵심 정의와 역할 ])")
    bullets: List[List[str]] = Field(
        description="3개의 불릿 항목. 각 항목은 ['▶ ', '소제목(16자 이내)', '• 상세 설명(24자 이내)'] 형식의 3원소 문자열 리스트"
    )
    cta: str = Field(description="하단 요약 또는 블로그 링크 유도 문구 (25자 이내)")
    narration: str = Field(description="이 슬라이드가 나오는 동안 읽을 나레이션 대본 (약 7~10초 분량, 65~85자 내외)")
    image_prompt: str = Field(
        default="Photorealistic shot of Korean engineers working in smart manufacturing plant, cinematic lighting, 8k",
        description="이 슬라이드의 핵심 내용과 나레이션 대본에 어울리는 16:9 가로 인물 또는 현장 상황 장면 이미지 생성용 상세 영문 프롬프트"
    )


class ClipPlanResponse(BaseModel):
    project_name: str = Field(description="영문 소문자 및 언더스코어로 된 짧은 프로젝트 이름 (예: spc_clip, mes_guide)")
    slide_1: Slide1Spec
    slide_2: StandardSlideSpec
    slide_3: StandardSlideSpec
    slide_4: StandardSlideSpec


def generate_clip_plan_from_blog(
    blog_text: str,
    api_key: Optional[str] = None,
    downloaded_images: Optional[List[str]] = None,
    status_callback: Optional[Callable[[str], None]] = None
) -> Dict:
    """
    블로그 본문을 바탕으로 네이버 클립 4컷 슬라이드 설정(data.json 구조) 및 30초 대본을 생성합니다.
    """
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError("Gemini API Key가 필요합니다. 좌측 사이드바에 API Key를 입력해주세요.")

    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=20000))

    prompt = f"""
당신은 제조/스마트공장/비즈니스 분야의 네이버 클립(9:16 숏폼) 전문 콘텐츠 디렉터입니다.
아래 블로그 본문 내용을 바탕으로 30~40초 분량의 네이버 클립 4컷 슬라이드 구성안과 각 컷별 나레이션 대본을 작성하세요.

[작성 규칙]
1. 1컷(slide_1): 시청자의 스크롤을 멈추게 하는 문제 제기 및 공감 후킹 (type: vertical_bg)
   - bullets는 정확히 4개 항목이며, 각 항목은 ["▶ ", "내용"] 또는 ["• ", "내용"] 형태의 길이 2짜리 배열이어야 합니다.
2. 2컷(slide_2): 핵심 개념 및 원리 정의 (highlight_color: [56, 189, 248])
   - bullets는 정확히 3개 항목이며, 각 항목은 ["▶ ", "핵심 키워드", "• 부연 설명"] 형태의 길이 3짜리 배열이어야 합니다.
3. 3컷(slide_3): 실제 현장 사례 및 도입 효과 (highlight_color: [52, 211, 153])
   - bullets는 정확히 3개 항목이며, 각 항목은 ["1. ", "핵심 효과", "• 구체적 설명"] 형태의 길이 3짜리 배열이어야 합니다.
4. 4컷(slide_4): 실무 적용 팁 3가지 및 하단 블로그 링크 유도 (highlight_color: [251, 191, 36])
   - bullets는 정확히 3개 항목이며, 각 항목은 ["▶ ", "체크 포인트", "• 실무 가이드"] 형태의 길이 3짜리 배열이어야 합니다.
   - 마지막 4컷의 narration 끝에는 항상 하단 블로그 링크 클릭을 유도하는 멘트를 포함하세요.
5. 각 텍스트는 모바일 세로 화면(1080x1920) 카드 안에 깔끔하게 들어가도록 간결하고 임팩트 있게 작성하세요.
6. image_prompt 작성 규칙 (슬라이드별 주제 100% 동적 맞춤):
   - 고정된 장면이 아니라, 각 슬라이드의 메인 제목(title), 서브 제목(subtitle), 대본(narration)의 핵심 주제와 키워드를 1:1로 반영하여 매번 완전히 새로운 장면 프롬프트를 작성하세요.
   - 만화(anime), 카툰, 피규어/인형, 3D 애니메이션 스타일은 절대로 나오지 않아야 합니다.
   - 인물 중심보다는 '실제 공장 자동화 라인, 산업용 로봇, 제어실 모니터 시뮬레이션 화면, 설비 배치 3D 디지털 트윈 화면, 정밀 설비 가동 모습' 등 전문적이고 신뢰감 있는 실제 산업 다큐멘터리 사진(Professional real-world DSLR photo)으로 프롬프트를 작성하세요.
   - 시각적 결(톤앤매너): 밝고 선명한 쿨화이트 산업용 조명, 깊고 선명한 초점, 실제 제조 설비 및 엔지니어링 환경.

[블로그 본문 내용]
{blog_text[:8000]}
"""

    models_to_try = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
        "gemini-3.8-flash",
        "gemini-4-argon",
    ]

    err_msgs = []
    plan = None

    def _call_model(model_name: str):
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ClipPlanResponse,
            ),
        )
        return ClipPlanResponse.model_validate_json(resp.text)

    for m in models_to_try:
        max_tries = 2
        for attempt in range(1, max_tries + 1):
            t_m = time.time()
            if status_callback:
                suffix = f" (재시도 {attempt}/{max_tries})" if attempt > 1 else ""
                status_callback(f"⏳ AI 모델 `{m}` 호출 중{suffix}...")
            try:
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(_call_model, m)
                    plan = future.result(timeout=20)
                if status_callback:
                    status_callback(f"✅ AI 모델 `{m}` 응답 완료 ({round(time.time() - t_m, 1)}초)")
                break
            except FuturesTimeoutError:
                err_msgs.append(f"{m}: 20초 시간 초과")
                if status_callback:
                    status_callback(f"⚠️ `{m}` 20초 시간 초과 → 다음 모델로 전환")
                break
            except Exception as e:
                short_err = str(e).splitlines()[0][:120]
                is_transient = ("503" in short_err or "UNAVAILABLE" in short_err or "high demand" in short_err.lower())
                if is_transient and attempt < max_tries:
                    if status_callback:
                        status_callback(f"⚠️ `{m}` 일시적 혼잡(503) → 1.5초 후 재시도...")
                    time.sleep(1.5)
                    continue
                err_msgs.append(f"{m}: {short_err}")
                if status_callback:
                    status_callback(f"⚠️ `{m}` 실패 ({round(time.time() - t_m, 1)}초) → 다음 모델로 전환")
                break
        if plan is not None:
            break

    if plan is None:
        raise RuntimeError("모든 AI 모델 연결 시도 실패: " + " | ".join(err_msgs))

    imgs = downloaded_images or []
    used_stock_urls: set = set()
    ts_tag = datetime.now().strftime("%H%M%S")

    # 슬라이드 1: 블로그 1번 사진 우선, 없으면 대본 맞춤 실사 스톡 사진 매칭
    if len(imgs) > 0 and os.path.exists(imgs[0]):
        bg_img = imgs[0]
    else:
        ctx1 = f"{plan.slide_1.title} {plan.slide_1.subtitle} {plan.slide_1.narration}"
        stock_path_1 = f"images/stock_slide_1_{ts_tag}.jpg"
        fetch_smart_stock_photo(ctx1, stock_path_1, width=1080, height=1920, seed_idx=0, used_urls=used_stock_urls)
        bg_img = stock_path_1 if os.path.exists(stock_path_1) else "images/slide1_bg.jpg"

    # 슬라이드 2: 블로그 2번 사진 우선, 없으면 대본 맞춤 실사 스톡 사진 매칭
    if len(imgs) > 1 and os.path.exists(imgs[1]):
        p1_img = imgs[1]
    else:
        b2_str = " ".join(" ".join(b) for b in plan.slide_2.bullets)
        ctx2 = f"{plan.slide_2.title} {plan.slide_2.subtitle} {b2_str} {plan.slide_2.narration}"
        stock_path_2 = f"images/stock_slide_2_{ts_tag}.jpg"
        fetch_smart_stock_photo(ctx2, stock_path_2, width=970, height=600, seed_idx=1, used_urls=used_stock_urls)
        p1_img = stock_path_2 if os.path.exists(stock_path_2) else "images/photo_1.png"

    # 슬라이드 3: 블로그 3번 사진 우선, 없으면 대본 맞춤 실사 스톡 사진 매칭
    if len(imgs) > 2 and os.path.exists(imgs[2]):
        p2_img = imgs[2]
    else:
        b3_str = " ".join(" ".join(b) for b in plan.slide_3.bullets)
        ctx3 = f"{plan.slide_3.title} {plan.slide_3.subtitle} {b3_str} {plan.slide_3.narration}"
        stock_path_3 = f"images/stock_slide_3_{ts_tag}.jpg"
        fetch_smart_stock_photo(ctx3, stock_path_3, width=970, height=600, seed_idx=2, used_urls=used_stock_urls)
        p2_img = stock_path_3 if os.path.exists(stock_path_3) else "images/photo_2.png"

    # 슬라이드 4: 블로그 4번 사진 우선, 없으면 1번 사진을 중복 재탕하지 않고 고유 실사 스톡 사진 매칭!
    if len(imgs) > 3 and os.path.exists(imgs[3]):
        p3_img = imgs[3]
    else:
        b4_str = " ".join(" ".join(b) for b in plan.slide_4.bullets)
        ctx4 = f"{plan.slide_4.title} {plan.slide_4.subtitle} {b4_str} {plan.slide_4.narration}"
        stock_path_4 = f"images/stock_slide_4_{ts_tag}.jpg"
        fetch_smart_stock_photo(ctx4, stock_path_4, width=970, height=600, seed_idx=3, used_urls=used_stock_urls)
        p3_img = stock_path_4 if os.path.exists(stock_path_4) else "images/photo_3.png"

    data_dict = {
        "project_name": plan.project_name or "clip_project",
        "font_bold": "font/bold.ttf",
        "font_regular": "font/regular.ttf",
        "slides": [
            {
                "type": "vertical_bg",
                "bg_image": bg_img,
                "badge": plan.slide_1.badge,
                "title": _normalize_text(plan.slide_1.title),
                "subtitle": plan.slide_1.subtitle,
                "card_badge": plan.slide_1.card_badge,
                "bullets": plan.slide_1.bullets,
                "cta": plan.slide_1.cta,
                "narration": plan.slide_1.narration,
                "image_prompt": plan.slide_1.image_prompt,
            },
            {
                "type": "standard_card",
                "photo": p1_img,
                "badge": plan.slide_2.badge,
                "title": _normalize_text(plan.slide_2.title),
                "subtitle": plan.slide_2.subtitle,
                "highlight_color": plan.slide_2.highlight_color,
                "card_badge": plan.slide_2.card_badge,
                "bullets": plan.slide_2.bullets,
                "cta": plan.slide_2.cta,
                "narration": plan.slide_2.narration,
                "image_prompt": plan.slide_2.image_prompt,
            },
            {
                "type": "standard_card",
                "photo": p2_img,
                "badge": plan.slide_3.badge,
                "title": _normalize_text(plan.slide_3.title),
                "subtitle": plan.slide_3.subtitle,
                "highlight_color": plan.slide_3.highlight_color,
                "card_badge": plan.slide_3.card_badge,
                "bullets": plan.slide_3.bullets,
                "cta": plan.slide_3.cta,
                "narration": plan.slide_3.narration,
                "image_prompt": plan.slide_3.image_prompt,
            },
            {
                "type": "standard_card",
                "photo": p3_img,
                "badge": plan.slide_4.badge,
                "title": _normalize_text(plan.slide_4.title),
                "subtitle": plan.slide_4.subtitle,
                "highlight_color": plan.slide_4.highlight_color,
                "card_badge": plan.slide_4.card_badge,
                "bullets": plan.slide_4.bullets,
                "cta": plan.slide_4.cta,
                "narration": plan.slide_4.narration,
                "image_prompt": plan.slide_4.image_prompt,
            },
        ]
    }
    return data_dict
