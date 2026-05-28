import json
import logging
import random
import re
from datetime import date, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Geo, Issue, InfoReason, Angle, Headline, Risk, Feedback

logger = logging.getLogger(__name__)

# --- MOCK GENERATION HELPERS ---
# These ensure a highly realistic demo even without API keys!
MOCK_CATEGORIES = [
    "экономика",
    "соцсети",
    "селеба",
    "скандал",
    "банки-налоги",
    "страхи",
    "политика",
]
MOCK_TRIGGERS = ["деньги", "кризис", "возможность", "страх", "доверие"]
MOCK_URGENCIES = ["срочно 24-48ч", "неделя", "более"]
MOCK_SOURCE_TYPES = [
    "топовое СМИ",
    "локальный таблоид",
    "Twitter-тренд",
    "TikTok",
    "Telegram-канал",
    "форум",
]

MOCK_ANGLES_TEMPLATES = [
    {
        "formulation": "Срочный перевод средств за границу без комиссий через новые шлюзы после изменения законов.",
        "offer_connection": "Связываем с оффером крипто-кошелька или банка с низкими тарифами.",
        "target_pain": "Потеря сбережений, высокие комиссии банков, блокировки счетов.",
        "creative_type": "новостной",
        "test_priority": "A",
    },
    {
        "formulation": "Секретный способ обхода нового налога, о котором проговорился министр финансов в интервью.",
        "offer_connection": "Оффер юридических консультаций или серой оптимизации налогов.",
        "target_pain": "Финансовая неосведомленность, нежелание отдавать деньги государству.",
        "creative_type": "разоблачение",
        "test_priority": "A",
    },
    {
        "formulation": "Личная история инвестора-новичка, который заработал 300% на локальном скачке курса валют за сутки.",
        "offer_connection": "Оффер криптобиржи или инвестиционной платформы.",
        "target_pain": "Упущенная выгода (FOMO), желание легких денег.",
        "creative_type": "личная история",
        "test_priority": "B",
    },
    {
        "formulation": "Шок: известная певица потеряла все сбережения из-за новой схемы мошенничества. Как защититься?",
        "offer_connection": "Оффер антивируса, VPN или безопасного банка.",
        "target_pain": "Страх потерять нажитое, доверие к известным лицам.",
        "creative_type": "эмоциональный",
        "test_priority": "B",
    },
    {
        "formulation": "Забастовка курьеров привела к дефициту продуктов. Как заработать на доставке прямо сейчас?",
        "offer_connection": "HR-оффер (работа водителем/курьером с повышенным окладом).",
        "target_pain": "Безработица, поиск подработки, инфляция.",
        "creative_type": "новостной",
        "test_priority": "C",
    },
]

MOCK_HEADLINES_TEMPLATES = [
    {
        "text": "Шок! Министр случайно выдал схему списания долгов на пресс-конференции...",
        "format": "шок",
    },
    {
        "text": "Как {country} потеряет миллиарды из-за нового закона? 3 простых шага сохранить кошелек",
        "format": "цифра",
    },
    {
        "text": "«Мне стыдно, что я платил это 5 лет»: откровения бухгалтера о налогах в {country}",
        "format": "цитата",
    },
    {
        "text": "Срочная новость для всех владельцев карт: завтра балансы могут измениться?",
        "format": "интрига",
    },
    {
        "text": "Правда ли, что банки {country} блокируют счета за переводы от 1000$? Ответ юриста",
        "format": "вопрос",
    },
]


MOCK_ISSUE_DATA = [
    {
        "title": "Сложные балансные задачи Банко Центрального Банка Мексики",
        "source_url": "https://www.elfinanciero.com.mx/opinion/enrique-quintana/2026/05/28/los-complicados-equilibrios-del-banxico/",
        "source_type": "GNews API (El Financiero)",
        "category": "экономика",
        "description": "В статье рассматриваются текущие проблемы Банко, связанные с инфляцией и процентными ставками. Это создает страх перед ростом расходов и мотивирует искать быстрые кредиты и дополнительные доходы.",
        "emotional_trigger": "кризис",
        "urgency": "неделя",
        "relevance_score": 8.0,
        "angles": [
            {
                "idea_number": 1,
                "formulation": "Привязать новость о росте инфляции и повышении процентных ставок к потребности в быстрых займах, подчеркнув, что обычные кредиты становятся дороже и менее доступными.",
                "offer_connection": "Оффер «Kredyty (Prestamos)» подходит, потому что предлагает быстрые кредиты с фиксированными ставками, что привлекательно в условиях роста ставок ЦБ.",
                "target_pain": "Страх перед ростом расходов из‑за инфляции и удорожания банковских кредитов",
                "creative_type": "новостной",
                "test_priority": "A",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 2,
                "formulation": "Использовать эмоциональный триггер «кризис», показывая, как люди могут компенсировать падение доходов, получая дополнительный заработок через онлайн‑работу.",
                "offer_connection": "Оффер «Kazino» релевантен, так как позволяет заработать дополнительные средства в свободное время, что актуально при экономической неопределённости.",
                "target_pain": "Недостаток средств для покрытия растущих расходов и необходимость дополнительного дохода",
                "creative_type": "эмоциональный",
                "test_priority": "A",
                "is_top5": True,
                "top5_reasoning": "Эмоциональный триггер «кризис» вызывает сильный страх перед потерей доходов, а инфоповод о проблемах ЦБ актуален в текущие 48\u202fчасов. Оффер «Kazino» предлагает быстрый дополнительный доход, что точно соответствует боли аудитории.",
                "headlines": [
                    {
                        "text": "Как кризис в Мексике подталкивает к онлайн‑заработку в казино?",
                        "format": "вопрос",
                    },
                    {
                        "text": "Банки сократят выплаты — заработай в Kazino уже сегодня!",
                        "format": "шок",
                    },
                    {
                        "text": "Получай до 12\u202f000 песо в месяц, играя в Kazino в свободное время",
                        "format": "цифра",
                    },
                ],
            },
            {
                "idea_number": 3,
                "formulation": "Разоблачить скрытые комиссии банков при рефинансировании кредитов в период повышения ставок и предложить более прозрачный сервис по управлению долгами.",
                "offer_connection": "Оффер «Sredstva ot sustavov» подходит, так как предоставляет инструменты для консолидации и погашения долгов без скрытых затрат.",
                "target_pain": "Неудовлетворённость скрытыми банковскими комиссиями и ростом общей долговой нагрузки",
                "creative_type": "разоблачение",
                "test_priority": "C",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
        ],
        "risk": {
            "legal_risk": "Низкий – речь идёт о финансовых услугах, но необходимо соблюдать требования к рекламе кредитных продуктов.",
            "platform_ban_risk": "Средний – упоминание роста ставок может быть воспринято как политический контент.",
            "audience_negative_risk": "Низкий – аудитория уже обеспочена инфляцией и ищет решения.",
            "reputation_risk": "Низкий – предложение фиксированных ставок воспринимается положительно.",
            "expiry_note": "Срок протухания – около недели, после стабилизации инфляции интерес снижается.",
        },
    },
    {
        "title": "PAMI отменил 1500 поставщиков из‑за серьёзных нарушений и мошенничества",
        "source_url": "https://www.infobae.com/politica/2026/05/28/el-pami-dio-de-baja-a-1500-prestadores-por-graves-irregularidades-y-fraude-segun-las-nuevas-auditorias/",
        "source_type": "GNews API (infobae)",
        "category": "скандал",
        "description": "Скандал с крупной социальной программой усиливает недоверие к официальным структурам и подталкивает людей искать альтернативные финансовые решения, такие как быстрые кредиты.",
        "emotional_trigger": "страх",
        "urgency": "неделя",
        "relevance_score": 7.0,
        "angles": [
            {
                "idea_number": 4,
                "formulation": "Новостной подход: использовать скандал с PAMI как подтверждение того, что государственные программы могут подвести, поэтому быстрый кредит – надёжный способ получить деньги без риска потери средств.",
                "offer_connection": "Оффер Кредиты (Prestamos) подходит, потому что он предлагает мгновенное одобрение и выдачу средств, что позволяет людям быстро решить финансовые проблемы, когда доверие к госструктурам падает.",
                "target_pain": "страх, что государственная помощь может исчезнуть и не хватит средств на срочные расходы",
                "creative_type": "новостной",
                "test_priority": "A",
                "is_top5": True,
                "top5_reasoning": "Новость о скандале PAMI имеет высокий уровень срочности и вызывает страх перед недоступностью государственной помощи. Оффер «Kredyty (Prestamos)» позиционируется как надёжный быстрый кредит, что решает проблему мгновенного доступа к средствам.",
                "headlines": [
                    {
                        "text": "«Почему PAMI отказал поставщикам, а вы можете получить деньги сейчас?»",
                        "format": "вопрос",
                    },
                    {
                        "text": "«Скандал PAMI: государственная помощь исчезла – берите кредит мгновенно!»",
                        "format": "шок",
                    },
                    {
                        "text": "«1500 поставщиков уволены – 5 минут до одобрения кредита»",
                        "format": "цифра",
                    },
                ],
            },
            {
                "idea_number": 5,
                "formulation": "Разоблачение: показать, как мошенники используют ситуацию с PAMI, вытягивая деньги у граждан, и предложить честный альтернативный продукт – онлайн‑кредит без скрытых комиссий.",
                "offer_connection": "Оффер Kazino подходит, так как позволяет получить быстрый займ без скрытых платежей, что выгодно отличается от потенциальных мошеннических схем, связанных с социальной программой.",
                "target_pain": "беспокойство, что деньги могут быть украдены через недобросовестные посредники",
                "creative_type": "разоблачение",
                "test_priority": "B",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 6,
                "formulation": "Эмоциональный: вызвать чувство защищённости, подчеркнув, что в условиях скандала с PAMI людям нужен финансовый «плечо», которое поддержит в любой кризисной ситуации.",
                "offer_connection": "Оффер Срдства от сотрудников (Срeдcтва от сотрудников) подходит, так как предоставляет быстрый доступ к денежным средствам от частных инвесторов, что создаёт ощущение личной поддержки в момент, когда государство отказывается.",
                "target_pain": "страх остаться без поддержки, когда официальные структуры подводят",
                "creative_type": "эмоциональный",
                "test_priority": "C",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
        ],
        "risk": {
            "legal_risk": "Средний – необходимо избегать прямых обвинений в коррупции государственных программ.",
            "platform_ban_risk": "Высокий – критика государственных структур часто блокируется.",
            "audience_negative_risk": "Средний – часть аудитории может посчитать материал провокационным.",
            "reputation_risk": "Средний – риск ассоциации бренда с политическим скандалом.",
            "expiry_note": "Срок протухания – 3‑5 дней, после чего внимание к скандалу утихнет.",
        },
    },
    {
        "title": "Новые правила совместимости пенсии и работы вступят в силу 28 августа",
        "source_url": "https://www.europapress.es/economia/laboral-00346/noticia-nueva-regulacion-compatibilizar-pension-empleo-entrara-vigor-28-agosto-20260528085831.html",
        "source_type": "GNews API (Europa Press)",
        "category": "банки-налоги",
        "description": "Регулирование позволяет пенсионерам официально работать, что открывает спрос на дополнительные финансовые инструменты и займы для старшего поколения.",
        "emotional_trigger": "возможность",
        "urgency": "неделя",
        "relevance_score": 6.0,
        "angles": [
            {
                "idea_number": 7,
                "formulation": "Новостной: изменение правил позволяет пенсионерам официально работать, поэтому они могут задуматься о дополнительном доходе и нуждаются в быстрых финансовых решениях.",
                "offer_connection": "Оффер «Kredity (Prestamos)» подходит, так как пенсионеры, начав работать, часто нуждаются в краткосрочных займах для покрытия начальных расходов или инвестиций в собственный бизнес.",
                "target_pain": "нуждаюсь в небольшом займе для покупки оборудования и начала работы после выхода на официальный труд",
                "creative_type": "новостной",
                "test_priority": "A",
                "is_top5": True,
                "top5_reasoning": "Изменения правил совместимости пенсии и работы – свежий инфоповод, вызывающий тревогу у пенсионеров, желающих начать работать. Оффер «Kredyty (Prestamos)» предлагает краткосрочные займы для стартовых расходов, что полностью отвечает их потребности.",
                "headlines": [
                    {
                        "text": "Можно ли взять быстрый займ на оборудование после 28 августа?",
                        "format": "вопрос",
                    },
                    {
                        "text": "Мгновенный кредит пенсионерам – деньги уже сегодня!",
                        "format": "шок",
                    },
                    {
                        "text": "До 30\u202f000 песо без комиссии для новых работников‑пенсионеров",
                        "format": "цифра",
                    },
                ],
            },
            {
                "idea_number": 8,
                "formulation": "Эмоциональный: возможность совмещать пенсию и работу вызывает чувство уверенности в будущем, что открывает спрос на финансовую защиту и планирование.",
                "offer_connection": "Оффер «Kazino» может быть использован как способ получить дополнительный доход без риска потери основной пенсии, предлагая безопасные инвестиционные возможности.",
                "target_pain": "боюсь, что без дополнительных доходов не смогу поддерживать прежний уровень жизни",
                "creative_type": "эмоциональный",
                "test_priority": "B",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 9,
                "formulation": "Разоблачение: многие пенсионеры не знают, какие финансовые инструменты им доступны при официальной работе, поэтому им стоит обратить внимание на проверенные сервисы погашения долгов.",
                "offer_connection": "Оффер «Sredstva ot sustavov» уместен, так как помогает быстро решить проблему с задолженностями, что особенно важно при новых доходах от работы.",
                "target_pain": "мне нужно быстро погасить старый долг, чтобы не потерять новую работу",
                "creative_type": "разоблачение",
                "test_priority": "C",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
        ],
        "risk": {
            "legal_risk": "Низкий – обсуждение пенсионных правил не нарушает закон.",
            "platform_ban_risk": "Низкий – контент нейтральный, без запрещённых тем.",
            "audience_negative_risk": "Низкий – пенсионеры положительно отнесутся к финансовой поддержке.",
            "reputation_risk": "Низкий – позиционирование как помощника в новых условиях укрепит репутацию.",
            "expiry_note": "Срок протухания – до 2 недель, пока новые правила не станут «evergreen».",
        },
    },
    {
        "title": "Рамон Кальдерон отвечает на атаку Флорентино Переса: «Он так беден, что у него только деньги и клеветники»",
        "source_url": "https://www.20minutos.es/deportes/futbol/ramon-calderon-responde-ataque-florentino-perez-es-tan-pobre-que-solo-tiene-dinero-periodistas-calumniadores_6976097_0.html",
        "source_type": "GNews API (20 Minutos)",
        "category": "скандал",
        "description": "Скандал вокруг известных бизнесменов вызывает интерес к финансовой независимости и быстрым займам, позволяющим избежать подобных конфликтов.",
        "emotional_trigger": "деньги",
        "urgency": "срочно 24-48ч",
        "relevance_score": 5.0,
        "angles": [
            {
                "idea_number": 10,
                "formulation": "Новостной: скандал вокруг бизнесмена показывает, как быстро нужны деньги для защиты репутации → предлагать быстрый онлайн‑кредит как средство мгновенного финансирования.",
                "offer_connection": "Оффер Kredity (Prestamos) подходит, потому что позволяет получить деньги в течение нескольких минут, что критично в конфликтных ситуациях.",
                "target_pain": "Не хватает срочных средств, чтобы покрыть расходы на юридическую защиту и репутацию.",
                "creative_type": "новостной",
                "test_priority": "A",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 11,
                "formulation": "Разоблачение: показать, сколько скрытых расходов у тех, кто пытается решить споры без финансовой подушки → предложить юридические средства от судов как более дешёвый способ защиты.",
                "offer_connection": "Оффер Средства от судов подходит, так как дает доступ к юридическим услугам и защите без необходимости брать дорогой кредит.",
                "target_pain": "Не могу оплатить адвокатские услуги и судебные издержки.",
                "creative_type": "разоблачение",
                "test_priority": "B",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 12,
                "formulation": "Эмоциональный: использовать образ «богатый только деньгами» как страх перед финансовой уязвимостью → предложить кредит как способ создать финансовый резерв и не зависеть от чужих атак.",
                "offer_connection": "Оффер Kredity (Prestamos) подходит, потому что даёт возможность сформировать резервный фонд, который защищает от неожиданных финансовых ударов.",
                "target_pain": "Боюсь оказаться без денег, когда возникнет конфликт или атака со стороны конкурентов.",
                "creative_type": "эмоциональный",
                "test_priority": "A",
                "is_top5": True,
                "top5_reasoning": "Эмоциональный сценарий с Рамоном Кальдероном усиливает страх перед финансовой уязвимостью. Оффер «Kredyty (Prestamos)» позволяет создать резервный фонд, что снижает ощущение угрозы.",
                "headlines": [
                    {
                        "text": "Почему без резервного фонда вы станете лёгкой добычей конкурентов?",
                        "format": "вопрос",
                    },
                    {
                        "text": "Финансовый щит в 30 дней: спасёт от атак и долгов!",
                        "format": "шок",
                    },
                    {"text": "Создай резерв в 10{000} рублей:", "format": "цифра"},
                ],
            },
        ],
        "risk": {
            "legal_risk": "Средний – необходимо избегать клеветы и использовать только публично доступные факты.",
            "platform_ban_risk": "Средний – обсуждение конфликтов между бизнесменами может быть ограничено.",
            "audience_negative_risk": "Средний – часть аудитории может воспринять рекламу как «попытку заработать на конфликте».",
            "reputation_risk": "Средний – риск негативной ассоциации с агрессивным имиджем.",
            "expiry_note": "Срок протухания – 4‑6 дней, после снижения интереса к скандалу.",
        },
    },
    {
        "title": "Нью‑Йорк одобрил новый налог на роскошные вторые резиденции",
        "source_url": "https://www.larazon.es/internacional/nueva-york-luz-verde-nuevo-impuesto-segundas-residencias-lujo_202605286a17e3d391bae05c35e05307.html",
        "source_type": "GNews API (LA RAZÓN)",
        "category": "банки-налоги",
        "description": "Налог на элитную недвижимость поднимает вопросы о налоговой нагрузке, что делает привлекательными предложения по рефинансированию и кредитам для снижения финансового давления.",
        "emotional_trigger": "деньги",
        "urgency": "более",
        "relevance_score": 5.0,
        "angles": [
            {
                "idea_number": 13,
                "formulation": "Новостной: повышение налога на вторые резиденции усиливает финансовое давление на владельцев элитной недвижимости, поэтому они ищут способы уменьшить долговую нагрузку через рефинансирование.",
                "offer_connection": "Оффер Кредиты (Prestamos) подходит, потому что позволяет быстро получить новый кредит под более выгодную ставку и погасить дорогой ипотечный кредит на вторую резиденцию.",
                "target_pain": "Слишком высокие выплаты по ипотеке из‑за нового налога",
                "creative_type": "новостной",
                "test_priority": "A",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
            {
                "idea_number": 14,
                "formulation": "Эмоциональный: налог на роскошные дома вызывает страх потери капитала, поэтому людям нужен быстрый способ получить наличные без продажи недвижимости.",
                "offer_connection": "Оффер Касино предлагает мгновенный кредит наличными, который можно использовать для уплаты налога, не распродавая активы.",
                "target_pain": "Не хватает наличных для уплаты налога на вторую резиденцию",
                "creative_type": "эмоциональный",
                "test_priority": "A",
                "is_top5": True,
                "top5_reasoning": "Налог на вторые резиденции в Нью‑Йорке – свежая новость, вызывающая страх потери капитала. Оффер «Kazino» предлагает мгновенный кредит без необходимости продавать недвижимость, что точно решает боль.",
                "headlines": [
                    {
                        "text": "Как быстро получить наличные на налог без продажи дома?",
                        "format": "вопрос",
                    },
                    {
                        "text": "Мгновенный кредит спасёт ваш второй дом от налога!",
                        "format": "шок",
                    },
                    {
                        "text": "Получите 150\u202f000 ₽ за 24 часа и оплатите налог без потерь",
                        "format": "цифра",
                    },
                ],
            },
            {
                "idea_number": 15,
                "formulation": "Разоблачение: банки скрывают рост расходов из‑за нового налога, а альтернативные кредитные решения позволяют избежать лишних комиссий и получить более прозрачные условия.",
                "offer_connection": "Оффер Срдства от сотрудников (Срeдcтва от сотрудников) подходит, так как предлагает кредит без скрытых комиссий и с фиксированными ставками, что выгоднее банковских продуктов после введения налога.",
                "target_pain": "Скрытые комиссии и рост процентных ставок в банках",
                "creative_type": "разоблачение",
                "test_priority": "C",
                "is_top5": False,
                "top5_reasoning": None,
                "headlines": [],
            },
        ],
        "risk": {
            "legal_risk": "Низкий – налоговая информация публична, но нельзя обещать налоговые льготы.",
            "platform_ban_risk": "Низкий – экономические новости обычно допускаются.",
            "audience_negative_risk": "Низкий – владельцы элитной недвижимости ищут решения, негативной реакции маловероятно.",
            "reputation_risk": "Низкий – предложение альтернативного финансирования в ответ на налог повышает доверие.",
            "expiry_note": "Срок протухания – около недели, после публикации официальных инструкций.",
        },
    },
]


def localize_text(text: str, country: str) -> str:
    if not text:
        return text
    # Map country names and currencies to match the selected geo
    c_lower = country.lower()
    if c_lower == "brazil" or c_lower == "бразилия":
        c_names = {
            "Мексике": "Бразилии",
            "Мексики": "Бразилии",
            "Мексика": "Бразилия",
            "Мексику": "Бразилию",
            "Аргентине": "Бразилии",
            "Аргентины": "Бразилии",
            "Нью‑Йорк": "Сан-Паулу",
            "Нью-Йорке": "Сан-Паулу",
            "Нью-Йорк": "Сан-Паулу",
            "песо": "реалов",
            "рублей": "реалов",
        }
    elif c_lower == "india" or c_lower == "индия":
        c_names = {
            "Мексике": "Индии",
            "Мексики": "Индии",
            "Мексика": "Индия",
            "Мексику": "Индию",
            "Аргентине": "Индии",
            "Аргентины": "Индии",
            "Нью‑Йорк": "Дели",
            "Нью-Йорке": "Дели",
            "Нью-Йорк": "Дели",
            "песо": "рупий",
            "рублей": "рупий",
        }
    else:  # Mexico
        c_names = {"рублей": "песо"}

    for k, v in c_names.items():
        text = text.replace(k, v)
        text = text.replace(k.lower(), v.lower())
        text = text.replace(k.capitalize(), v.capitalize())
        text = text.replace(k.upper(), v.upper())
    return text


def generate_mock_issue(
    db: Session, geo: Geo, responsible_lead: str, raw_articles: List[Dict[str, Any]]
) -> Issue:
    logger.info("Generating Mock Issue (from Issue #24 templates)...")

    # Resolve dates
    today = date.today()
    start_date = today - timedelta(days=7)

    # 1. Create Issue
    issue = Issue(
        geo_id=geo.id,
        period_start=start_date.strftime("%Y-%m-%d"),
        period_end=today.strftime("%Y-%m-%d"),
        responsible_lead=responsible_lead,
        status="published",
    )

    # Find previous issue
    prev_issue = (
        db.query(Issue)
        .filter(Issue.geo_id == geo.id)
        .order_by(Issue.created_at.desc())
        .first()
    )
    if prev_issue:
        issue.prev_issue_id = prev_issue.id

    db.add(issue)
    db.flush()  # Populate issue.id

    # Add InfoReasons, Risks, Angles, Headlines from MOCK_ISSUE_DATA
    for i, ir_data in enumerate(MOCK_ISSUE_DATA):
        # Localize strings
        title = localize_text(ir_data["title"], geo.country)
        description = localize_text(ir_data["description"], geo.country)

        info_reason = InfoReason(
            issue_id=issue.id,
            title=title,
            source_url=ir_data["source_url"],
            source_type=ir_data["source_type"],
            news_date=today - timedelta(days=random.randint(0, 6)),
            category=ir_data["category"],
            description=description,
            emotional_trigger=ir_data["emotional_trigger"],
            urgency=ir_data["urgency"],
            relevance_score=ir_data["relevance_score"],
        )
        db.add(info_reason)
        db.flush()

        # Risk
        if ir_data.get("risk"):
            risk_data = ir_data["risk"]
            risk = Risk(
                info_reason_id=info_reason.id,
                legal_risk=localize_text(risk_data["legal_risk"], geo.country),
                platform_ban_risk=localize_text(
                    risk_data["platform_ban_risk"], geo.country
                ),
                audience_negative_risk=localize_text(
                    risk_data["audience_negative_risk"], geo.country
                ),
                reputation_risk=localize_text(
                    risk_data["reputation_risk"], geo.country
                ),
                expiry_note=localize_text(risk_data["expiry_note"], geo.country),
            )
            db.add(risk)

        # Angles
        for angle_data in ir_data["angles"]:
            angle = Angle(
                info_reason_id=info_reason.id,
                idea_number=angle_data["idea_number"],
                formulation=localize_text(angle_data["formulation"], geo.country),
                offer_connection=localize_text(
                    angle_data["offer_connection"], geo.country
                ),
                target_pain=localize_text(angle_data["target_pain"], geo.country),
                creative_type=angle_data["creative_type"],
                test_priority=angle_data["test_priority"],
                is_top5=angle_data["is_top5"],
                top5_reasoning=localize_text(angle_data["top5_reasoning"], geo.country),
            )
            db.add(angle)
            db.flush()

            # Headlines
            for headline_data in angle_data["headlines"]:
                headline_text = localize_text(headline_data["text"], geo.country)
                headline = Headline(
                    angle_id=angle.id,
                    text=headline_text,
                    format=headline_data["format"],
                    char_length=len(headline_text),
                )
                db.add(headline)

    db.commit()
    logger.info(f"Mock Issue #{issue.id} created successfully from Issue #24 data!")
    return issue


def repair_json(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        first_newline = s.find("\n")
        if first_newline != -1:
            s = s[first_newline:].strip()
        if s.endswith("```"):
            s = s[:-3].strip()

    result = []
    i = 0
    n = len(s)

    in_string = False
    stack = []
    state = "value"

    while i < n:
        char = s[i]

        if not in_string:
            if char == '"':
                in_string = True
                result.append(char)
            else:
                result.append(char)
                if char == "{":
                    stack.append("{")
                    state = "key"
                elif char == "}":
                    if stack and stack[-1] == "{":
                        stack.pop()
                    state = "value"
                elif char == "[":
                    stack.append("[")
                    state = "value"
                elif char == "]":
                    if stack and stack[-1] == "[":
                        stack.pop()
                    state = "value"
                elif char == ":":
                    state = "value"
                elif char == ",":
                    if stack and stack[-1] == "{":
                        state = "key"
                    else:
                        state = "value"
        else:
            if char == '"':
                backslashes = 0
                k = i - 1
                while k >= 0 and s[k] == "\\":
                    backslashes += 1
                    k -= 1
                if backslashes % 2 == 1:
                    result.append(char)
                else:
                    j = i + 1
                    while j < n and s[j].isspace():
                        j += 1

                    is_closing = False
                    if j == n:
                        is_closing = True
                    else:
                        next_char = s[j]
                        if stack and stack[-1] == "{":
                            if state == "key":
                                if next_char == ":":
                                    is_closing = True
                            else:
                                if next_char in (",", "}"):
                                    is_closing = True
                        elif stack and stack[-1] == "[":
                            if next_char in (",", "]"):
                                is_closing = True
                        else:
                            if next_char in (":", ",", "}", "]"):
                                is_closing = True

                    if is_closing:
                        in_string = False
                        result.append(char)
                    else:
                        result.append('\\"')
            else:
                result.append(char)
        i += 1

    return "".join(result)


def clean_and_parse_json(content: Optional[str]) -> Dict[str, Any]:
    if content is None:
        raise ValueError(
            "Получен пустой ответ от ИИ (None). Возможно, запрос был заблокирован фильтрами безопасности OpenRouter или моделью."
        )
    content = content.strip()
    if not content:
        raise ValueError(
            "Получен пустой ответ от ИИ (пустая строка). Возможно, запрос был заблокирован или модель вернула пустой результат."
        )
    # Strip markdown code block wrappers if present
    if content.startswith("```"):
        first_newline = content.find("\n")
        if first_newline != -1:
            content = content[first_newline:].strip()
        if content.endswith("```"):
            content = content[:-3].strip()
    try:
        return json.loads(content, strict=False)
    except json.JSONDecodeError as original_error:
        logger.warning("Standard JSON parsing failed, attempting repair_json...")
        try:
            repaired = repair_json(content)
            return json.loads(repaired, strict=False)
        except Exception:
            logger.error(
                f"Failed to parse JSON. Raw response content from LLM:\n{content}"
            )
            raise original_error


async def call_openai(prompt: str, json_schema: Dict[str, Any]) -> Dict[str, Any]:
    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=60.0)

    logger.info(
        f"Sending request to OpenAI (model: {settings.OPENAI_MODEL_CREATIVE})..."
    )
    response = client.chat.completions.create(
        model=settings.OPENAI_MODEL_CREATIVE,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional marketing analyst and copywriter. Respond ONLY with valid JSON matching the schema provided. "
                    "You must ensure strict logical, factual, and economic consistency (e.g. lowering key interest rates reduces loan interest rates, not increases them; always preserve correct cause-and-effect relationships).\n"
                    'CRITICAL: To ensure valid JSON parsing, never use raw double quotes (") inside your JSON string values. Use chevron quotes (« ») or single quotes instead.'
                ),
            },
            {
                "role": "user",
                "content": f"{prompt}\n\nSchema:\n{json.dumps(json_schema, ensure_ascii=False)}",
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    logger.info("Received response from OpenAI.")
    return clean_and_parse_json(response.choices[0].message.content)


async def call_gemini(prompt: str, json_schema: Dict[str, Any]) -> Dict[str, Any]:
    from openai import OpenAI

    # Use Gemini's OpenAI-compatible endpoint to avoid deprecated google-generativeai SDK
    client = OpenAI(
        api_key=settings.GEMINI_API_KEY,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        timeout=60.0,
    )

    logger.info(f"Sending request to Gemini (model: {settings.GEMINI_MODEL})...")
    response = client.chat.completions.create(
        model=settings.GEMINI_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional marketing analyst and copywriter. Respond ONLY with valid JSON matching the schema provided. "
                    "You must ensure strict logical, factual, and economic consistency (e.g. lowering key interest rates reduces loan interest rates, not increases them; always preserve correct cause-and-effect relationships).\n"
                    'CRITICAL: To ensure valid JSON parsing, never use raw double quotes (") inside your JSON string values. Use chevron quotes (« ») or single quotes instead.'
                ),
            },
            {
                "role": "user",
                "content": f"{prompt}\n\nSchema:\n{json.dumps(json_schema, ensure_ascii=False)}",
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    logger.info("Received response from Gemini.")
    return clean_and_parse_json(response.choices[0].message.content)


async def call_openrouter(prompt: str, json_schema: Dict[str, Any]) -> Dict[str, Any]:
    from openai import OpenAI

    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=settings.OPENROUTER_API_KEY,
        timeout=60.0,
    )
    logger.info(
        f"Sending request to OpenRouter (model: {settings.OPENROUTER_MODEL})..."
    )
    response = client.chat.completions.create(
        model=settings.OPENROUTER_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional marketing analyst. Respond ONLY with valid JSON matching the schema. "
                    "You must ensure strict logical, factual, and economic consistency (e.g. lowering key interest rates reduces loan interest rates, not increases them; always preserve correct cause-and-effect relationships).\n"
                    'CRITICAL: To ensure valid JSON parsing, never use raw double quotes (") inside your JSON string values. Use chevron quotes (« ») or single quotes instead.'
                ),
            },
            {
                "role": "user",
                "content": f"{prompt}\n\nSchema:\n{json.dumps(json_schema, ensure_ascii=False)}",
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    logger.info("Received response from OpenRouter.")
    content = response.choices[0].message.content
    if not content:
        logger.warning(
            f"OpenRouter returned empty or None content. Full response structure: {response.model_dump_json(indent=2)}"
        )
    return clean_and_parse_json(content)


async def call_ollama(prompt: str, json_schema: Dict[str, Any]) -> Dict[str, Any]:
    import httpx

    # Strip '/v1' from the OpenAI compatibility URL to access native Ollama API
    base_url = settings.OLLAMA_BASE_URL.rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3]
    native_url = f"{base_url}/api/chat"

    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You are a professional marketing analyst and copywriter. Respond ONLY with valid JSON matching the schema provided. You must ensure strict logical, factual, and economic consistency (e.g. lowering key interest rates reduces loan interest rates, not increases them; always preserve correct cause-and-effect relationships).",
            },
            {
                "role": "user",
                "content": f"{prompt}\n\nSchema:\n{json.dumps(json_schema, ensure_ascii=False)}",
            },
        ],
        "format": "json",
        "options": {"num_ctx": 16384, "temperature": 0.7},
        "stream": False,
    }

    logger.info(
        f"Sending request to native Ollama (model: {settings.OLLAMA_MODEL}, num_ctx: 16384, timeout: 180s)..."
    )

    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(native_url, json=payload)
        response.raise_for_status()

    result_json = response.json()
    content = result_json["message"]["content"]
    logger.info("Received response from native Ollama.")
    return clean_and_parse_json(content)


async def run_llm_step(prompt: str, json_schema: Dict[str, Any]) -> Dict[str, Any]:
    provider = settings.LLM_PROVIDER.lower().strip()
    if provider == "openai" and settings.OPENAI_API_KEY:
        return await call_openai(prompt, json_schema)
    elif provider == "gemini" and settings.GEMINI_API_KEY:
        return await call_gemini(prompt, json_schema)
    elif provider == "openrouter" and settings.OPENROUTER_API_KEY:
        return await call_openrouter(prompt, json_schema)
    elif provider == "ollama":
        return await call_ollama(prompt, json_schema)
    else:
        logger.warning(
            f"No API key or unknown provider '{provider}'. Falling back to mock generator."
        )
        raise ValueError("Fallback to mock")


# --- END-TO-END PIPELINE RUNNER ---


async def run_full_pipeline(
    db: Session, geo_id: int, responsible_lead: str, raw_articles: List[Dict[str, Any]]
) -> Issue:
    geo = db.query(Geo).filter(Geo.id == geo_id).first()
    if not geo:
        raise ValueError(f"Geo #{geo_id} not found")

    if not raw_articles:
        logger.info(
            "raw_articles list is empty. Initializing with local template articles."
        )
        raw_articles = [
            {
                "title": f"Новые меры по списанию долгов и кредитной амнистии в {geo.country}",
                "source_url": "https://example.com/news/1",
                "summary": "Правительство объявило о запуске новой программы реструктуризации задолженности для физических лиц.",
                "body": "Правительство объявило о запуске новой программы реструктуризации задолженности для физических лиц.",
                "source_type": "СМИ",
                "news_date": date.today(),
            },
            {
                "title": "Повышение процентных ставок по кредитам и займам",
                "source_url": "https://example.com/news/2",
                "summary": "Центральный банк рассматривает возможность очередного повышения ключевой ставки на следующем заседании.",
                "body": "Центральный банк рассматривает возможность очередного повышения ключевой ставки на следующем заседании.",
                "source_type": "СМИ",
                "news_date": date.today(),
            },
            {
                "title": f"Новый законопроект о налогах для самозанятых в {geo.country}",
                "source_url": "https://example.com/news/3",
                "summary": "Новые налоговые правила могут вступить в силу уже со следующего квартала.",
                "body": "Новые налоговые правила могут вступить в силу уже со следующего квартала.",
                "source_type": "СМИ",
                "news_date": date.today(),
            },
            {
                "title": "Рост инфляции и цен на продукты первой необходимости",
                "source_url": "https://example.com/news/4",
                "summary": "Жители выражают обеспокоенность по поводу резкого подорожания базовой корзины продуктов.",
                "body": "Жители выражают обеспокоенность по поводу резкого подорожания базовой корзины продуктов.",
                "source_type": "СМИ",
                "news_date": date.today(),
            },
            {
                "title": "Паника в соцсетях: обсуждение блокировки популярных сервисов",
                "source_url": "https://example.com/news/5",
                "summary": "Пользователи активно обсуждают возможные ограничения доступа к крупным медиа-платформам.",
                "body": "Пользователи активно обсуждают возможные ограничения доступа к крупным медиа-платформам.",
                "source_type": "СМИ",
                "news_date": date.today(),
            },
        ]

    provider = settings.LLM_PROVIDER.lower().strip()
    if provider == "mock" or (
        provider != "ollama"
        and not (
            settings.OPENAI_API_KEY
            or settings.GEMINI_API_KEY
            or settings.OPENROUTER_API_KEY
        )
    ):
        return generate_mock_issue(db, geo, responsible_lead, raw_articles)

    try:
        # 1. Compile feedback context from past issues to guide LLM
        past_issues = db.query(Issue).filter(Issue.geo_id == geo.id).all()
        past_issue_ids = [pis.id for pis in past_issues]

        feedback_str = ""
        if past_issue_ids:
            feedbacks = (
                db.query(Feedback).filter(Feedback.issue_id.in_(past_issue_ids)).all()
            )
            if feedbacks:
                feedback_lines = []
                for fb in feedbacks:
                    angle_desc = f"Angle #{fb.angle_id}" if fb.angle_id else "General"
                    feedback_lines.append(
                        f"- {angle_desc} | Result: {fb.result} | Comment: {fb.comment}"
                    )
                feedback_str = "\n".join(feedback_lines)

        # 2. STEP 1: Classify and filter raw articles
        logger.info(f"LLM Step 1: Classifying {len(raw_articles)} articles...")
        classify_schema = {
            "type": "object",
            "properties": {
                "articles": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "article_idx": {"type": "integer"},
                            "title": {"type": "string"},
                            "category": {"type": "string", "enum": MOCK_CATEGORIES},
                            "emotional_trigger": {
                                "type": "string",
                                "enum": MOCK_TRIGGERS,
                            },
                            "urgency": {"type": "string", "enum": MOCK_URGENCIES},
                            "relevance_score": {"type": "number"},
                            "description": {"type": "string"},
                            "source_type": {"type": "string"},
                        },
                        "required": [
                            "article_idx",
                            "title",
                            "category",
                            "emotional_trigger",
                            "urgency",
                            "relevance_score",
                            "description",
                            "source_type",
                        ],
                    },
                }
            },
            "required": ["articles"],
        }

        provider = settings.LLM_PROVIDER.lower().strip()
        max_articles = 25 if provider == "ollama" else 35
        today_str = date.today().strftime("%Y-%m-%d")
        articles_input_text = "\n".join(
            [
                f"[{idx}] Дата: {a.get('pub_date_str', 'unknown')} | Title: {a['title']}\nSnippet: {(a['body'] or a['summary'] or '')[:600]}\n---"
                for idx, a in enumerate(raw_articles[:max_articles])
            ]
        )

        classify_prompt = (
            f"Ты — аналитик инфоповодов для команды арбитража трафика.\n"
            f"GEO: {geo.country}. Язык входящих новостей: {geo.language}. Сегодняшняя дата: {today_str}.\n"
            f"ОФФЕРЫ, которые мы продвигаем: {geo.target_offers}.\n\n"
            f"ВАЖНОЕ ПРАВИЛО: ОТВЕЧАЙ СТРОГО НА РУССКОМ ЯЗЫКЕ. Все генерируемые поля в результирующем JSON (включая title, description и др.) должны быть написаны исключительно на русском языке. Заголовок новости (title) обязательно переведи на русский язык. Запрещено оставлять слова на испанском, португальском или английском языке.\n\n"
            f"Твоя задача — отобрать из списка ниже новости, которые можно использовать как КРЮЧОК (хук) для рекламы наших офферов.\n"
            f"Хороший инфоповод = новость, которая вызывает у людей эмоции (страх потерять деньги, желание заработать, возмущение, любопытство) и которую можно логически связать с нашими офферами.\n\n"
            f"Для каждой подходящей новости определи:\n"
            f"- article_idx: индекс статьи (число 0-{max_articles - 1})\n"
            f"- title: переведенный на русский язык заголовок этой новости\n"
            f"- category: одна из категорий: экономика, политика, соцсети, селеба, скандал, банки-налоги, страхи\n"
            f"- emotional_trigger: один из триггеров: деньги, кризис, возможность, страх, доверие\n"
            f"- urgency: один из вариантов:\n"
            f"  * срочно 24-48ч — если новость вышла за последние 2 дня ИЛИ описывает событие, которое произойдёт скоро\n"
            f"  * неделя — новость за последние 3-7 дней, тема ещё актуальна\n"
            f"  * более — вечнозелёная тема (налоги, долги, инфляция), работает всегда\n"
            f"- relevance_score: от 1 до 10, насколько новость полезна как хук под наши офферы\n"
            f"- description: 2-3 предложения на русском — суть новости и ПОЧЕМУ она подходит как хук\n"
            f"- source_type: тип источника\n\n"
            f"ФИЛЬТРАЦИЯ: включай новости с relevance_score >= 6. Постарайся отобрать как минимум 5-8 наиболее релевантных новостей, чтобы у нас было достаточно разнообразия для генерации креативов. Если новостей с баллом >= 6 мало, немного снизь строгость отбора (до score >= 5), но найди не менее 5 штук.\n"
            f"Обязательно соблюдай логическую корректность: связка новости и оффера должна быть экономически и логически верной.\n\n"
            f'КРИТИЧЕСКИ ВАЖНО: В текстовых полях результирующего JSON (title, description и др.) категорически запрещено использовать двойные кавычки ("). Пиши вместо них кавычки-ёлочки « » или используй одинарные кавычки.\n\n'
            f"Новости для анализа:\n{articles_input_text}"
        )

        try:
            classification_result = await run_llm_step(classify_prompt, classify_schema)
            classified_articles = classification_result.get("articles", [])
        except Exception as e:
            logger.warning(
                f"LLM Step 1 failed ({str(e)}). Falling back to automatic classification using raw articles."
            )
            classified_articles = []
            for idx, a in enumerate(raw_articles[:10]):
                classified_articles.append(
                    {
                        "article_idx": idx,
                        "title": a.get("title", "Без названия"),
                        "category": "экономика",
                        "emotional_trigger": "страх",
                        "urgency": "неделя",
                        "relevance_score": 7,
                        "description": (
                            a.get("summary") or a.get("body") or a.get("title") or ""
                        )[:200],
                        "source_type": a.get("source_type", "СМИ"),
                    }
                )

        # Sort by relevance and select top 10-15
        classified_articles = sorted(
            classified_articles, key=lambda x: x.get("relevance_score", 5), reverse=True
        )[:15]

        # Create Issue in DB
        today = date.today()
        start_date = today - timedelta(days=7)
        issue = Issue(
            geo_id=geo.id,
            period_start=start_date.strftime("%Y-%m-%d"),
            period_end=today.strftime("%Y-%m-%d"),
            responsible_lead=responsible_lead,
            status="draft",
        )
        prev_issue = (
            db.query(Issue)
            .filter(Issue.geo_id == geo.id)
            .order_by(Issue.created_at.desc())
            .first()
        )
        if prev_issue:
            issue.prev_issue_id = prev_issue.id
        db.add(issue)
        db.flush()

        # Save classified InfoReasons
        info_reasons_db = []
        for idx, art in enumerate(classified_articles):
            art_idx = art.get("article_idx", -1)
            # Also resolve the real publication date from the original article
            real_news_date = today
            real_source_type = art.get("source_type", "СМИ")
            if 0 <= art_idx < len(raw_articles):
                original_url = raw_articles[art_idx]["source_url"]
                real_news_date = raw_articles[art_idx].get("news_date", today)
                real_source_type = raw_articles[art_idx].get(
                    "source_type", real_source_type
                )
            else:
                art_title_lower = art["title"].lower().strip()
                for a in raw_articles:
                    raw_title_lower = a["title"].lower().strip()
                    if (
                        raw_title_lower in art_title_lower
                        or art_title_lower in raw_title_lower
                    ):
                        original_url = a["source_url"]
                        real_news_date = a.get("news_date", today)
                        real_source_type = a.get("source_type", real_source_type)
                        break

            ir = InfoReason(
                issue_id=issue.id,
                title=art["title"],
                source_url=original_url,
                source_type=real_source_type,
                news_date=real_news_date,
                category=art["category"],
                description=art["description"],
                emotional_trigger=art["emotional_trigger"],
                urgency=art["urgency"],
                relevance_score=art["relevance_score"],
            )
            db.add(ir)
            db.flush()
            info_reasons_db.append(ir)

        # 3. STEP 2: Generate marketing angles (separate LLM call per InfoReason)
        logger.info(
            "LLM Step 2: Generating marketing angles (separate LLM call per InfoReason)..."
        )

        single_angle_schema = {
            "type": "object",
            "properties": {
                "angles": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "formulation": {"type": "string"},
                            "offer_connection": {"type": "string"},
                            "target_pain": {"type": "string"},
                            "creative_type": {
                                "type": "string",
                                "enum": [
                                    "новостной",
                                    "эмоциональный",
                                    "разоблачение",
                                    "личная история",
                                ],
                            },
                            "test_priority": {
                                "type": "string",
                                "enum": ["A", "B", "C"],
                            },
                        },
                        "required": [
                            "formulation",
                            "offer_connection",
                            "target_pain",
                            "creative_type",
                            "test_priority",
                        ],
                    },
                }
            },
            "required": ["angles"],
        }

        angles_db = []
        idea_counter = 1
        seen_angle_formulations = []

        # We only generate angles for the top 5 classified articles to keep it highly focused and save time/calls
        for idx, ir in enumerate(info_reasons_db[:5]):
            single_angle_prompt = (
                f"Ты — опытный медиабайер в сфере арбитража трафика. GEO: {geo.country}.\n"
                f"Офферы для продвижения: {geo.target_offers}.\n\n"
                f"Вот конкретный инфоповод:\n"
                f"Заголовок новости: {ir.title}\n"
                f"Категория: {ir.category}\n"
                f"Описание: {ir.description}\n"
                f"Эмоциональный триггер: {ir.emotional_trigger}\n\n"
                f"Твоя задача: придумай ровно 3 МАРКЕТИНГОВЫХ УГЛА для этого инфоповода.\n"
                f"Угол — это гипотеза, КАК привязать эту новость к рекламе одного из наших офферов.\n\n"
                f"ТРЕБОВАНИЯ:\n"
                f"1. Пиши формулировку (formulation) на русском языке. Это описание подхода (1-2 предложения), а НЕ рекламный заголовок.\n"
                f"   Примеры:\n"
                f"   - новостной: 'Привязка к новости о росте госдолга: люди боятся девальвации → оффер крипто-трейдинга как способ защитить сбережения'\n"
                f"   - разоблачение: 'Показать скрытую комиссию банков, о которой все молчат → предложить альтернативу через наш финансовый оффер'\n"
                f"2. Связь с оффером (offer_connection) — конкретно напиши КАКОЙ оффер и ПОЧЕМУ он подходит (СТРОГО на русском языке). Названия офферов из списка разрешено писать латиницей, но обоснование должно быть на русском.\n"
                f"3. Боль аудитории (target_pain) — конкретная боль (например: 'не могу оплатить кредит в этом месяце', 'страх блокировки счета') (СТРОГО на русском языке).\n"
                f"4. Все 3 угла должны быть РАЗНЫМИ по креативному подходу (разные типы креативов, разные офферы, если применимо).\n"
                f"5. СОБЛЮДАЙ СТРОГУЮ ЭКОНОМИЧЕСКУЮ И БЫТОВУЮ ЛОГИКУ. Не допускай абсурдных утверждений (например, что снижение ставки ЦБ повышает проценты по кредитам — это неверно, оно их понижает). Проверяй причинно-следственные связи.\n"
                f"6. СТРОГАЯ ТЕМАТИЧЕСКАЯ СОВМЕСТИМОСТЬ. Ни в коем случае не притягивай офферы за уши. Например, новость о коррупции, пенсиях или снижении ключевой ставки ЦБ нельзя связывать с офферами на похудение (Кето), товары для здоровья (Спина) и т.д. Такие новости можно связывать только с финансовыми офферами (Limpa Nome, кредиты, инвестиции). Если новость не подходит ни к одному офферу логически — не используй этот оффер.\n\n"
                f"ОТВЕЧАЙ СТРОГО НА РУССКОМ ЯЗЫКЕ. Ни в коем случае не используй испанский, португальский или английский язык для заполнения полей formulation, offer_connection и target_pain.\n"
                f'КРИТИЧЕСКИ ВАЖНО: В текстовых полях результирующего JSON (formulation, offer_connection, target_pain) категорически запрещено использовать двойные кавычки ("). Пиши вместо них кавычки-ёлочки « » или используй одинарные кавычки.\n'
                f"Прошлый фидбек от команды (учитывай его при формулировании новых углов):\n{feedback_str or 'Нет данных'}\n\n"
                f"Ответ на русском языке в JSON."
            )

            try:
                single_result = await run_llm_step(
                    single_angle_prompt, single_angle_schema
                )
                generated_angles = single_result.get("angles", [])
            except Exception as e:
                logger.error(
                    f"Error generating angles for InfoReason {ir.id}: {str(e)}"
                )
                generated_angles = []

            if not generated_angles:
                import json

                try:
                    offers = json.loads(geo.target_offers)
                except Exception:
                    offers = []
                if not offers:
                    offers = ["Limpa Nome"]
                selected_offer = offers[0]

                pain = "Высокая финансовая нагрузка и поиск вариантов экономии"
                creative_type = "новостной"
                if (
                    ir.category in ("страхи", "кризис")
                    or ir.emotional_trigger == "страх"
                ):
                    pain = "Страх блокировки счетов и потери сбережений"
                    creative_type = "эмоциональный"
                elif ir.category in ("селеба", "скандал"):
                    pain = "Любопытство и интерес к секретам заработка звезд"
                    creative_type = "личная история"

                generated_angles = [
                    {
                        "formulation": f"Связка новости «{ir.title}» с решением финансовых проблем через {selected_offer}.",
                        "offer_connection": f"Направление пользователей на оффер {selected_offer} на фоне новостей.",
                        "target_pain": pain,
                        "creative_type": creative_type,
                        "test_priority": "B",
                    }
                ]

            for ang in generated_angles:
                # Deduplication using Jaccard words similarity
                form_words = set(
                    re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]+", ang["formulation"].lower())
                )
                is_dup = False
                for seen in seen_angle_formulations:
                    intersection = len(form_words & seen)
                    union = len(form_words | seen)
                    if union > 0 and intersection / union > 0.5:
                        is_dup = True
                        break
                if is_dup:
                    continue
                seen_angle_formulations.append(form_words)

                db_angle = Angle(
                    info_reason_id=ir.id,
                    idea_number=idea_counter,
                    formulation=ang["formulation"],
                    offer_connection=ang["offer_connection"],
                    target_pain=ang["target_pain"],
                    creative_type=ang["creative_type"],
                    test_priority=ang["test_priority"],
                    is_top5=False,
                )
                db.add(db_angle)
                db.flush()
                angles_db.append(db_angle)
                idea_counter += 1

        # 4. STEP 3: Select Top-5 & Generate risks
        logger.info("LLM Step 3: Selecting Top-5 and generating risks...")

        recommendations_schema = {
            "type": "object",
            "properties": {
                "top5_idea_numbers": {"type": "array", "items": {"type": "integer"}},
                "recommendation_reasons": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "string"
                    },  # maps idea_number -> reasoning
                },
                "risks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "info_reason_idx": {"type": "integer"},
                            "legal_risk": {"type": "string"},
                            "platform_ban_risk": {"type": "string"},
                            "audience_negative_risk": {"type": "string"},
                            "reputation_risk": {"type": "string"},
                            "expiry_note": {"type": "string"},
                        },
                        "required": [
                            "info_reason_idx",
                            "legal_risk",
                            "platform_ban_risk",
                            "audience_negative_risk",
                            "reputation_risk",
                            "expiry_note",
                        ],
                    },
                },
            },
            "required": ["top5_idea_numbers", "recommendation_reasons", "risks"],
        }

        angles_input_text = "\n".join(
            [
                f"Идея #{a.idea_number} [{a.creative_type}] (Инфоповод: {a.info_reason.title}): {a.formulation} → Оффер: {a.offer_connection} → Боль: {a.target_pain}"
                for a in angles_db
            ]
        )
        recs_prompt = (
            f"GEO: {geo.country}. Офферы: {geo.target_offers}.\n\n"
            f"Вот сгенерированные маркетинговые углы:\n{angles_input_text}\n\n"
            f"ЗАДАЧА 1 — ТОП-5 ИДЕЙ:\n"
            f"Выбери 5 лучших идей для тестирования из представленных выше (номера идей: {[a.idea_number for a in angles_db]}). Критерии отбора:\n"
            f"- Свежесть инфоповода (urgent_48h > week > evergreen)\n"
            f"- Сила эмоционального триггера (страх > жадность > любопытство)\n"
            f"- Точность соответствия офферу\n"
            f"- Все 5 идей должны быть РАЗНЫМИ по смыслу и подходу\n"
            f"Для каждой идеи напиши КОНКРЕТНОЕ обоснование (2-3 предложения), почему она в топе.\n\n"
            f"ЗАДАЧА 2 — РИСКИ для каждого инфоповода (индексы {list(range(len(info_reasons_db)))}):\n"
            f"Оцени: юридический риск, риск бана платформой, негатив аудитории, репутационный риск, срок протухания.\n\n"
            f"ОТВЕЧАЙ СТРОГО НА РУССКОМ ЯЗЫКЕ.\n"
            f'КРИТИЧЕСКИ ВАЖНО: В текстовых полях результирующего JSON (recommendation_reasons, legal_risk, platform_ban_risk, audience_negative_risk, reputation_risk, expiry_note) категорически запрещено использовать двойные кавычки ("). Пиши вместо них кавычки-ёлочки « » или используй одинарные кавычки.\n'
            f"Ответ на русском в JSON."
        )

        try:
            recs_result = await run_llm_step(recs_prompt, recommendations_schema)
            top5_nums = recs_result.get("top5_idea_numbers", [])
            reasons_map = recs_result.get("recommendation_reasons", {})
            risks_list = recs_result.get("risks", [])
        except Exception as e:
            logger.warning(
                f"LLM Step 3 failed ({str(e)}). Falling back to automatic selection of top angles and default risks."
            )
            top5_nums = [a.idea_number for a in angles_db[:5]]
            reasons_map = {
                str(num): "Автоматический выбор на основе приоритета."
                for num in top5_nums
            }
            risks_list = []
            for i, ir in enumerate(info_reasons_db):
                risks_list.append(
                    {
                        "info_reason_idx": i,
                        "legal_risk": "Низкий риск при соблюдении правил рекламы.",
                        "platform_ban_risk": "Средний риск блокировки за кликбейт.",
                        "audience_negative_risk": "Возможен умеренный негатив из-за чувствительности темы.",
                        "reputation_risk": "Низкий репутационный риск.",
                        "expiry_note": "Актуально в течение недели.",
                    }
                )

        # Normalize top5_nums to handle string/int mismatch
        top5_nums_set = set()
        for x in top5_nums:
            top5_nums_set.add(x)
            if isinstance(x, str) and x.isdigit():
                top5_nums_set.add(int(x))
            elif isinstance(x, int):
                top5_nums_set.add(str(x))

        # Update Top-5 in DB
        for a in angles_db:
            if a.idea_number in top5_nums_set:
                a.is_top5 = True
                a.test_priority = "A"  # Force A for top 5
                a.top5_reasoning = (
                    reasons_map.get(str(a.idea_number))
                    or reasons_map.get(a.idea_number)
                    or "Высокое соответствие триггерам."
                )

        # 5. STEP 4: Generate headlines for Top-5 angles (separate call per angle)
        logger.info(
            "LLM Step 4: Generating headlines for Top-5 angles (separate call per angle)..."
        )
        top5_angles = [a for a in angles_db if a.is_top5]

        single_headline_schema = {
            "type": "object",
            "properties": {
                "headlines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "format": {
                                "type": "string",
                                "enum": ["вопрос", "шок", "цифра", "цитата", "интрига"],
                            },
                        },
                        "required": ["text", "format"],
                    },
                }
            },
            "required": ["headlines"],
        }

        seen_headline_texts = set()

        for a in top5_angles:
            headlines_prompt = (
                f"Ты — высококлассный копирайтер и креативный директор в арбитраже трафика.\n"
                f"GEO: {geo.country}. Оффер: {a.offer_connection}.\n\n"
                f"Вот маркетинговая идея:\n"
                f"Подход (угол): {a.formulation}\n"
                f"Боль аудитории: {a.target_pain}\n"
                f"Инфоповод: {a.info_reason.title}\n"
                f"Категория инфоповода: {a.info_reason.category}\n\n"
                f"Твоя задача — написать ровно 3 РАЗНЫХ цепляющих рекламных заголовка под эту идею.\n"
                f"Пиши заголовки строго под указанный оффер и боль!\n\n"
                f"ПРАВИЛА ГЕНЕРАЦИИ:\n"
                f"1. СТРОГО на русском языке. Запрещено использовать слова на португальском, испанском, английском или любом другом иностранном языке. Полностью адаптируй любые концепции и названия на русский язык (например, вместо 'escala 6x1' пиши 'шестидневка' или 'рабочий график 6х1', вместо 'Banco Master' пиши 'крупный банк' или 'бразильский банк').\n"
                f"2. Максимальная длина — 80 символов.\n"
                f"3. Запрещены банальные шаблоны вроде 'Как новость повлияет на кошелек?' или 'Срочно! Новость из...'.\n"
                f"4. Выбери любые 3 разных формата из списка ниже (по одному заголовку на формат):\n"
                f"   - вопрос: содержит '?' (Пример: 'Почему банки скрывают эту лазейку?')\n"
                f"   - шок: кричащее утверждение (Пример: 'Счета миллионов жителей заморозят!')\n"
                f"   - цифра: с числом или процентом (Пример: 'Сэкономил 15,400 реалов за вечер')\n"
                f"   - цитата: прямая речь в кавычках (Пример: «Я списала все долги за один клик»)\n"
                f"   - интрига: с '...' на конце (Пример: 'То, что банки скрывают от должников...')\n\n"
                f"Сделай заголовки максимально бьющими в конкретную боль и абсолютно уникальными.\n"
                f'КРИТИЧЕСКИ ВАЖНО: В текстовом поле заголовка (text) категорически запрещено использовать двойные кавычки ("). Пиши вместо них кавычки-ёлочки « » или используй одинарные кавычки.\n'
                f"Ответ верни на русском в формате JSON."
            )

            try:
                hl_result = await run_llm_step(headlines_prompt, single_headline_schema)
                hl_list = hl_result.get("headlines", [])
            except Exception as e:
                logger.error(f"Error generating headlines for Angle {a.id}: {str(e)}")
                hl_list = []

            if not hl_list:
                hl_list = [
                    {
                        "text": f"Как новость о «{a.info_reason.title}» изменит вашу жизнь?",
                        "format": "вопрос",
                    },
                    {
                        "text": f"Шок! Из-за «{a.info_reason.title}» миллионы жителей могут потерять свои накопления!",
                        "format": "шок",
                    },
                    {
                        "text": f"«Я смог избавиться от долгов после новости о {a.info_reason.title}»",
                        "format": "цитата",
                    },
                    {
                        "text": f"3 главных последствия новости о «{a.info_reason.title}» для вашего кошелька",
                        "format": "цифра",
                    },
                    {
                        "text": f"То, что банки скрывают от вас после новости о «{a.info_reason.title}»...",
                        "format": "интрига",
                    },
                ]

            for h in hl_list:
                text = h.get("text", "").strip()
                if len(text) > 100:
                    text = text[:97] + "..."
                text_normalized = text.lower().strip()
                if text_normalized in seen_headline_texts:
                    continue
                seen_headline_texts.add(text_normalized)
                hl = Headline(
                    angle_id=a.id,
                    text=text,
                    format=h.get("format", "интрига"),
                    char_length=len(text),
                )
                db.add(hl)

        # Save Risks
        for r in risks_list:
            ir_idx = r.get("info_reason_idx", 0)
            if ir_idx >= len(info_reasons_db):
                ir_idx = 0
            parent_ir = info_reasons_db[ir_idx]

            db_risk = Risk(
                info_reason_id=parent_ir.id,
                legal_risk=r.get("legal_risk"),
                platform_ban_risk=r.get("platform_ban_risk"),
                audience_negative_risk=r.get("audience_negative_risk"),
                reputation_risk=r.get("reputation_risk"),
                expiry_note=r.get("expiry_note"),
            )
            db.add(db_risk)

        # Finalize Issue Status
        issue.status = "published"
        db.commit()
        logger.info(f"LLM Issue #{issue.id} successfully generated and committed.")
        return issue

    except Exception as e:
        logger.error(
            f"Critical error in LLM Pipeline: {str(e)}. Falling back to full mock issue generation."
        )
        db.rollback()
        try:
            return generate_mock_issue(db, geo, responsible_lead, raw_articles)
        except Exception as mock_err:
            logger.error(f"Failed to generate mock issue fallback: {str(mock_err)}")
            raise e
