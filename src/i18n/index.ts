import en from './en.json';
import zh from './zh.json';

type TranslationDict = typeof en;
type Lang = 'en' | 'zh';

const translations: Record<Lang, TranslationDict> = { en, zh };

/**
 * Get translation for a key
 * @param key Dot-separated key path (e.g., 'cli.title')
 * @param lang Language code ('en' or 'zh')
 * @param params Optional parameters for template interpolation (e.g., {threshold: 3})
 */
export function t(key: string, lang: Lang = 'zh', params?: Record<string, string | number>): string {
  const keys = key.split('.');
  let value: any = translations[lang];

  for (const k of keys) {
    if (value && typeof value === 'object' && k in value) {
      value = value[k];
    } else {
      // Fallback to Chinese if key not found
      value = translations.zh;
      for (const k2 of keys) {
        if (value && typeof value === 'object' && k2 in value) {
          value = value[k2];
        } else {
          return key; // Return key if not found in any language
        }
      }
      break;
    }
  }

  if (typeof value !== 'string') {
    return key;
  }

  // Template interpolation
  if (params) {
    return value.replace(/\{(\w+)\}/g, (_, paramKey) => {
      return params[paramKey] !== undefined ? String(params[paramKey]) : `{${paramKey}}`;
    });
  }

  return value;
}

/**
 * Detect language from CLI arguments or environment
 */
export function detectLang(langArg?: string): Lang {
  if (langArg === 'en' || langArg === 'zh') {
    return langArg;
  }
  return 'zh'; // Default to Chinese
}

/**
 * Get all supported languages
 */
export function getSupportedLanguages(): { code: Lang; name: string }[] {
  return [
    { code: 'zh', name: '中文' },
    { code: 'en', name: 'English' },
  ];
}

export type { Lang, TranslationDict };
