"""
Languages API Route

Provides endpoints for listing supported languages and translation pairs.
"""
from fastapi import APIRouter
from config import SUPPORTED_LANGUAGES, LANGUAGE_MODELS
from models.schemas import LanguageInfo

router = APIRouter(tags=["Languages"])


@router.get("/languages", response_model=list[LanguageInfo])
async def list_languages():
    """
    List all supported languages.
    
    Returns language codes, names, and availability as source/target.
    """
    languages = []
    
    # Check which languages are available as source/target
    source_langs = set()
    target_langs = set()
    for pair in LANGUAGE_MODELS.keys():
        src, tgt = pair.split("-")
        source_langs.add(src)
        target_langs.add(tgt)
    
    for code, name in SUPPORTED_LANGUAGES.items():
        languages.append(LanguageInfo(
            code=code,
            name=name,
            available_as_source=code in source_langs,
            available_as_target=code in target_langs,
        ))
    
    return languages


@router.get("/languages/pairs")
async def list_translation_pairs():
    """
    List all supported translation pairs with model information.
    """
    pairs = []
    for key, model in LANGUAGE_MODELS.items():
        src, tgt = key.split("-")
        pairs.append({
            "source_code": src,
            "source_name": SUPPORTED_LANGUAGES.get(src, src),
            "target_code": tgt,
            "target_name": SUPPORTED_LANGUAGES.get(tgt, tgt),
            "model": model,
        })
    return pairs
