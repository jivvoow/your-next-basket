"""Hand-written synthetic catalog (D-021): 14 categories x 2 aisles, generic product
names (no real brands), and hand-defined "bought together" bundles.

Nothing here is derived from any real dataset.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

# category key -> (Korean name, icon key, [aisle A, aisle B], [(base item, aisle index)], [modifiers])
CATEGORIES: list[tuple[str, str, str, list[str], list[tuple[str, int]], list[str]]] = [
    ("fruit", "과일", "fruit", ["신선 과일", "냉동·건과일"],
     [("바나나", 0), ("사과", 0), ("딸기", 0), ("블루베리", 0), ("오렌지", 0), ("포도", 0), ("키위", 0), ("레몬", 0),
      ("아보카도", 0), ("복숭아", 0), ("냉동 망고", 1), ("냉동 베리믹스", 1), ("건크랜베리", 1)], ["", "유기농 ", "소포장 "]),
    ("vegetable", "채소", "vegetable", ["잎·열매채소", "뿌리·양념채소"],
     [("양상추", 0), ("시금치", 0), ("방울토마토", 0), ("오이", 0), ("브로콜리", 0), ("버섯", 0), ("애호박", 0),
      ("감자", 1), ("당근", 1), ("양파", 1), ("마늘", 1), ("대파", 1), ("생강", 1)], ["", "유기농 ", "손질 "]),
    ("dairy", "유제품·계란", "dairy", ["우유·요거트", "치즈·버터·계란"],
     [("우유", 0), ("저지방 우유", 0), ("그릭 요거트", 0), ("떠먹는 요거트", 0), ("두유", 0), ("생크림", 0),
      ("슬라이스 치즈", 1), ("파마산 치즈", 1), ("모차렐라 치즈", 1), ("버터", 1), ("계란", 1)], ["", "유기농 ", "대용량 "]),
    ("meat", "정육·수산", "meat", ["육류", "수산"],
     [("닭가슴살", 0), ("돼지고기 앞다리", 0), ("소고기 등심", 0), ("다진 소고기", 0), ("베이컨", 0), ("햄", 0),
      ("연어", 1), ("새우", 1), ("고등어", 1), ("오징어", 1), ("참치회", 1)], ["", "무항생제 ", "소포장 "]),
    ("bakery", "베이커리", "bakery", ["식빵·빵", "디저트"],
     [("식빵", 0), ("통밀 식빵", 0), ("베이글", 0), ("모닝빵", 0), ("바게트", 0), ("크루아상", 0),
      ("머핀", 1), ("쿠키", 1), ("케이크 조각", 1), ("도넛", 1), ("스콘", 1)], ["", "미니 ", "냉동 "]),
    ("beverage", "음료", "beverage", ["생수·탄산", "커피·차·주스"],
     [("생수", 0), ("탄산수", 0), ("콜라", 0), ("사이다", 0), ("이온음료", 0),
      ("원두 커피", 1), ("캡슐 커피", 1), ("녹차", 1), ("오렌지 주스", 1), ("사과 주스", 1), ("콤부차", 1)], ["", "제로 ", "대용량 "]),
    ("snack", "간식", "snack", ["과자", "초콜릿·견과"],
     [("감자칩", 0), ("팝콘", 0), ("크래커", 0), ("프레첼", 0), ("쌀과자", 0), ("나초", 0),
      ("다크 초콜릿", 1), ("밀크 초콜릿", 1), ("아몬드", 1), ("믹스 너트", 1), ("에너지바", 1)], ["", "저염 ", "대용량 "]),
    ("frozen", "냉동식품", "frozen", ["냉동 간편식", "아이스크림"],
     [("냉동 만두", 0), ("냉동 피자", 0), ("냉동 볶음밥", 0), ("냉동 치킨너겟", 0), ("냉동 감자튀김", 0), ("냉동 새우볶음밥", 0),
      ("바닐라 아이스크림", 1), ("초코 아이스크림", 1), ("과일 셔벗", 1), ("아이스바", 1)], ["", "대용량 ", "1인분 "]),
    ("grain", "곡물·면", "grain", ["쌀·잡곡·가루", "파스타·면"],
     [("백미", 0), ("현미", 0), ("귀리", 0), ("밀가루", 0), ("잡곡 믹스", 0),
      ("스파게티면", 1), ("펜네", 1), ("우동면", 1), ("소면", 1), ("라면", 1), ("쌀국수면", 1)], ["", "유기농 ", "소포장 "]),
    ("sauce", "소스·양념", "sauce", ["소스·드레싱", "양념·오일"],
     [("토마토 파스타소스", 0), ("크림 파스타소스", 0), ("발사믹 드레싱", 0), ("마요네즈", 0), ("케첩", 0), ("굴소스", 0),
      ("간장", 1), ("고추장", 1), ("올리브유", 1), ("설탕", 1), ("카레 분말", 1), ("소금", 1)], ["", "저염 ", "대용량 "]),
    ("canned", "통조림·간편식", "canned", ["통조림", "즉석식품"],
     [("참치캔", 0), ("옥수수캔", 0), ("병아리콩캔", 0), ("토마토캔", 0), ("스팸", 0),
      ("즉석밥", 1), ("컵수프", 1), ("즉석 카레", 1), ("김치", 1), ("두부", 1), ("반찬 세트", 1)], ["", "저염 ", "대용량 "]),
    ("breakfast", "아침식사", "breakfast", ["시리얼·그래놀라", "스프레드·잼"],
     [("콘플레이크", 0), ("그래놀라", 0), ("오트밀", 0), ("초코 시리얼", 0), ("뮤즐리", 0),
      ("딸기잼", 1), ("땅콩버터", 1), ("꿀", 1), ("메이플 시럽", 1), ("누텔라풍 초코잼", 1)], ["", "저당 ", "대용량 "]),
    ("household", "생활용품", "household", ["주방·세탁", "욕실·위생"],
     [("주방세제", 0), ("수세미", 0), ("키친타월", 0), ("세탁세제", 0), ("섬유유연제", 0), ("지퍼백", 0),
      ("화장지", 1), ("샴푸", 1), ("바디워시", 1), ("치약", 1), ("칫솔", 1)], ["", "리필 ", "대용량 "]),
    ("baby_pet", "베이비·반려", "baby_pet", ["유아용품", "반려동물"],
     [("기저귀", 0), ("물티슈", 0), ("유아 과자", 0), ("이유식", 0), ("아기 로션", 0),
      ("강아지 사료", 1), ("고양이 사료", 1), ("강아지 간식", 1), ("고양이 모래", 1), ("배변패드", 1)], ["", "대용량 ", "소포장 "]),
]

# hand-defined "bought together" bundles: lists of (category key, base item)
BUNDLES: list[tuple[str, list[tuple[str, str]]]] = [
    ("파스타", [("grain", "스파게티면"), ("sauce", "토마토 파스타소스"), ("dairy", "파마산 치즈"), ("vegetable", "마늘")]),
    ("크림 파스타", [("grain", "펜네"), ("sauce", "크림 파스타소스"), ("vegetable", "버섯"), ("meat", "베이컨")]),
    ("토스트 아침", [("bakery", "식빵"), ("dairy", "계란"), ("dairy", "버터"), ("breakfast", "딸기잼")]),
    ("시리얼 아침", [("breakfast", "콘플레이크"), ("dairy", "우유"), ("fruit", "바나나")]),
    ("요거트 볼", [("dairy", "그릭 요거트"), ("breakfast", "그래놀라"), ("fruit", "블루베리"), ("breakfast", "꿀")]),
    ("샐러드", [("vegetable", "양상추"), ("vegetable", "방울토마토"), ("vegetable", "오이"), ("sauce", "발사믹 드레싱")]),
    ("카레", [("vegetable", "감자"), ("vegetable", "당근"), ("vegetable", "양파"), ("sauce", "카레 분말")]),
    ("김치찌개", [("canned", "김치"), ("canned", "두부"), ("meat", "돼지고기 앞다리"), ("vegetable", "대파")]),
    ("스테이크", [("meat", "소고기 등심"), ("vegetable", "버섯"), ("sauce", "올리브유"), ("sauce", "소금")]),
    ("베이킹", [("grain", "밀가루"), ("dairy", "버터"), ("dairy", "계란"), ("sauce", "설탕")]),
    ("영화 간식", [("snack", "감자칩"), ("snack", "팝콘"), ("beverage", "콜라")]),
    ("커피 타임", [("beverage", "원두 커피"), ("dairy", "우유"), ("bakery", "쿠키")]),
    ("아기 돌봄", [("baby_pet", "기저귀"), ("baby_pet", "물티슈"), ("baby_pet", "유아 과자")]),
    ("반려견", [("baby_pet", "강아지 사료"), ("baby_pet", "강아지 간식"), ("baby_pet", "배변패드")]),
    ("주방 청소", [("household", "주방세제"), ("household", "수세미"), ("household", "키친타월")]),
    ("간편 저녁", [("frozen", "냉동 만두"), ("sauce", "간장"), ("canned", "즉석밥")]),
    ("생선 구이", [("meat", "연어"), ("fruit", "레몬"), ("vegetable", "브로콜리")]),
    ("샌드위치", [("bakery", "식빵"), ("meat", "햄"), ("dairy", "슬라이스 치즈"), ("vegetable", "양상추")]),
]


@dataclass(frozen=True)
class Catalog:
    departments: pd.DataFrame  # department_id, department, icon
    aisles: pd.DataFrame  # aisle_id, aisle, department_id
    products: pd.DataFrame  # product_id, product_name, aisle_id, department_id, base, category


def build_catalog(n_products: int = 400) -> Catalog:
    """Deterministic: products are base x modifier combos in a fixed order, round-robin across categories."""
    n_cat = len(CATEGORIES)
    per_cat = [n_products // n_cat + (1 if i < n_products % n_cat else 0) for i in range(n_cat)]
    deps, aisles, prods = [], [], []
    pid = 1
    for ci, (key, name, icon, aisle_names, bases, mods) in enumerate(CATEGORIES):
        dep_id = ci + 1
        deps.append((dep_id, name, icon, key))
        for ai, an in enumerate(aisle_names):
            aisles.append((dep_id * 2 - 1 + ai, an, dep_id))
        combos = [(m, b, a) for m in mods for (b, a) in bases]  # all bases first without modifier, then with modifiers
        if len(combos) < per_cat[ci]:
            raise ValueError(f"category {key}: not enough name combinations")
        for m, b, a in combos[: per_cat[ci]]:
            prods.append((pid, f"{m}{b}", dep_id * 2 - 1 + a, dep_id, b, key))
            pid += 1
    return Catalog(
        pd.DataFrame(deps, columns=["department_id", "department", "icon", "category"]),
        pd.DataFrame(aisles, columns=["aisle_id", "aisle", "department_id"]),
        pd.DataFrame(prods, columns=["product_id", "product_name", "aisle_id", "department_id", "base", "category"]),
    )
