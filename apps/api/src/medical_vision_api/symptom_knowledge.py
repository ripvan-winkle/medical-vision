"""Frozen public chest-pleural education excerpt for ordinary follow-ups."""

from .mass_size import frozen_answer

PLEURAL_SYMPTOMS = {
    "knowledge_id": "K7",
    "label": "胸膜疾病的常见症状",
    "concept": {
        "text": "NHLBI 将胸痛、气短和咳嗽列为各类胸膜疾病（包括气胸）的常见症状。",
        "kind": "authored_explanation",
    },
    "excerpt": {
        "text": "Chest pain, shortness of breath, and coughing are common symptoms of all types of pleural disorders",
        "kind": "source_quote",
    },
    "limitation": "这些症状也可见于其他情况，仅凭症状或本图分类分数无法判断是否有气胸。",
    "source": {
        "title": "Pleural Disorders · What Are Pleural Disorders?",
        "organization": "National Heart, Lung, and Blood Institute; National Institutes of Health; U.S. Department of Health and Human Services",
        "version": "2022-03-24",
        "location": "总述末段",
        "url": "https://www.nhlbi.nih.gov/health/pleural-disorders",
    },
    "license": {
        "name": "Public domain",
        "url": "https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo",
    },
}


def pneumothorax_symptoms():
    return frozen_answer(PLEURAL_SYMPTOMS, "vision-nhlbi-pleural-symptoms-v1", "E4")
