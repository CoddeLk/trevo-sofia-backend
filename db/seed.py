from sqlalchemy.orm import Session

from app.models.gamification import Mission, StoreItem, Trophy

INITIAL_MISSIONS = [
    {
        "title": "Check-in diário no TREVO",
        "description": "Abra o app e registre o seu acompanhamento do dia.",
        "reward_coins": 10,
        "reward_xp": 25,
        "is_daily": True,
        "is_active": True,
    },
    {
        "title": "Dia limpo sem apostas",
        "description": "Complete mais um dia firme no seu objetivo sem apostar.",
        "reward_coins": 20,
        "reward_xp": 50,
        "is_daily": True,
        "is_active": True,
    },
    {
        "title": "Momento de respiro",
        "description": "Faça uma pausa consciente quando bater vontade ou ansiedade.",
        "reward_coins": 15,
        "reward_xp": 30,
        "is_daily": True,
        "is_active": True,
    },
]

INITIAL_TROPHIES = [
    {
        "code": "STREAK_1_DAY",
        "name": "Primeiro Passo",
        "description": "Completou 1 dia sem apostar.",
        "required_streak_days": 1,
    },
    {
        "code": "STREAK_7_DAYS",
        "name": "Uma Semana Firme",
        "description": "Completou 7 dias consecutivos sem apostar.",
        "required_streak_days": 7,
    },
    {
        "code": "STREAK_30_DAYS",
        "name": "Mês da Virada",
        "description": "Completou 30 dias consecutivos sem apostar.",
        "required_streak_days": 30,
    },
]

INITIAL_STORE_ITEMS = [
    {
        "code": "THEME_EMERALD",
        "name": "Tema Esmeralda Calmo",
        "description": "Paleta visual exclusiva em tons de verde esmeralda para o aplicativo.",
        "category": "theme",
        "price_coins": 100,
        "icon_name": "palette",
        "is_consumable": False,
        "is_active": True,
    },
    {
        "code": "THEME_MIDNIGHT",
        "name": "Tema Modo Noturno Profundo",
        "description": "Interface escura de baixo brilho ideal para uso noturno.",
        "category": "theme",
        "price_coins": 150,
        "icon_name": "moon",
        "is_consumable": False,
        "is_active": True,
    },
    {
        "code": "AVATAR_PHOENIX",
        "name": "Avatar Fênix",
        "description": "Emblema especial de recomeço e superação para o seu perfil.",
        "category": "avatar",
        "price_coins": 200,
        "icon_name": "flame",
        "is_consumable": False,
        "is_active": True,
    },
    {
        "code": "BADGE_GUARDIAN",
        "name": "Distintivo Guardião do Foco",
        "description": "Selo exibido ao lado do seu nome no ranking da comunidade.",
        "category": "badge",
        "price_coins": 300,
        "icon_name": "shield",
        "is_consumable": False,
        "is_active": True,
    },
]


def seed_gamification_data(db: Session) -> None:
    for item in INITIAL_MISSIONS:
        exists = db.query(Mission).filter(
            Mission.title == item["title"]).first()
        if not exists:
            db.add(Mission(**item))

    for item in INITIAL_TROPHIES:
        exists = db.query(Trophy).filter(Trophy.code == item["code"]).first()
        if not exists:
            db.add(Trophy(**item))

    for item in INITIAL_STORE_ITEMS:
        exists = db.query(StoreItem).filter(
            StoreItem.code == item["code"]).first()
        if not exists:
            db.add(StoreItem(**item))

    db.commit()
