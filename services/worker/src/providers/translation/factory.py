from .identity import IdentityTranslationProvider


def build_translation_provider(settings: object):
    return IdentityTranslationProvider()
