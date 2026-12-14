import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';

export const DEFAULT_STYLE_PROFILE_ID = 'xhs_ai_tech';

interface StyleContextValue {
  styleProfileId: string;
  setStyleProfileId: (id: string) => void;
}

const StyleContext = createContext<StyleContextValue>({
  styleProfileId: DEFAULT_STYLE_PROFILE_ID,
  setStyleProfileId: () => undefined,
});

const STORAGE_KEY = 'xhs-pla.style-profile';

function readStoredProfile(): string {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return stored && stored.trim() ? stored : DEFAULT_STYLE_PROFILE_ID;
  } catch {
    return DEFAULT_STYLE_PROFILE_ID;
  }
}

/** 风格选择在多个页面之间共享（生成选题、生成脚本都要用），因此放到 Context。 */
export function StyleProvider({ children }: { children: ReactNode }) {
  const [styleProfileId, setState] = useState<string>(() => readStoredProfile());

  const setStyleProfileId = useCallback((id: string) => {
    setState(id);
    try {
      window.localStorage.setItem(STORAGE_KEY, id);
    } catch {
      // localStorage 不可用时不影响主流程
    }
  }, []);

  const value = useMemo<StyleContextValue>(
    () => ({ styleProfileId, setStyleProfileId }),
    [styleProfileId, setStyleProfileId],
  );

  return <StyleContext.Provider value={value}>{children}</StyleContext.Provider>;
}

export function useStyleProfile(): StyleContextValue {
  return useContext(StyleContext);
}
