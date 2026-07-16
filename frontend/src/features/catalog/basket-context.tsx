import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { CatalogAsset } from "@/types/api";

const STORAGE_KEY = "autogov_request_basket";

interface BasketContextValue {
  assets: CatalogAsset[];
  add: (asset: CatalogAsset) => void;
  remove: (assetId: string) => void;
  clear: () => void;
  has: (assetId: string) => boolean;
}

const BasketContext = createContext<BasketContextValue | null>(null);

function initialAssets(): CatalogAsset[] {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    if (!value) return [];
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? (parsed as CatalogAsset[]).slice(0, 50) : [];
  } catch {
    return [];
  }
}

export function BasketProvider({ children }: { children: ReactNode }) {
  const [assets, setAssets] = useState<CatalogAsset[]>(initialAssets);

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(assets));
  }, [assets]);

  const value = useMemo<BasketContextValue>(
    () => ({
      assets,
      add: (asset) =>
        setAssets((current) =>
          current.some((item) => item.id === asset.id) ? current : [...current, asset].slice(0, 50),
        ),
      remove: (assetId) => setAssets((current) => current.filter((item) => item.id !== assetId)),
      clear: () => setAssets([]),
      has: (assetId) => assets.some((item) => item.id === assetId),
    }),
    [assets],
  );

  return <BasketContext.Provider value={value}>{children}</BasketContext.Provider>;
}

export function useBasket() {
  const value = useContext(BasketContext);
  if (!value) throw new Error("useBasket must be used inside BasketProvider");
  return value;
}
