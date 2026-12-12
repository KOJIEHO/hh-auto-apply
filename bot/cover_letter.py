from config import APPLICANT_NAME, DEFAULT_COVER_SIGNATURE

BASE_TEMPLATE = """Здравствуйте!

{name_prefix}Я backend-разработчик (Python) с опытом > 4 лет.
Подхожу под вакансию благодаря опыту с {skills_line}.
Работал с микросервисами, интеграциями (REST/Kafka), DevOps-практиками (CI/CD, Kubernetes, Helm, ArgoCD).
Буду рад обсудить детали и задачи.

{signature}
"""

def build_skills_line(matched_skills):
    if not matched_skills:
        return "Python и современными web-фреймворками (Django, FastAPI)"
    ms = sorted(matched_skills)
    return ", ".join(ms[:6]) + (" и др." if len(ms) > 6 else "")

def generate_letter(matched_skills):
    return BASE_TEMPLATE.format(
        name_prefix=f"Меня зовут {APPLICANT_NAME}. " if APPLICANT_NAME else "",
        skills_line=build_skills_line(matched_skills),
        signature=DEFAULT_COVER_SIGNATURE
    )
