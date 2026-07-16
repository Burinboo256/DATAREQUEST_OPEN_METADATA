import { ArrowRight, ShoppingBasket, X } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useBasket } from "@/features/catalog/basket-context";

export function BasketPanel() {
  const basket = useBasket();

  return (
    <aside className="border border-slate-200 bg-white shadow-panel" aria-labelledby="basket-heading">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <ShoppingBasket className="h-5 w-5 text-blue-700" aria-hidden="true" />
          <h2 id="basket-heading" className="text-sm font-bold text-slate-950">
            รายการข้อมูลที่เลือก
          </h2>
        </div>
        <span className="text-sm font-bold text-blue-700">{basket.assets.length}</span>
      </div>
      {basket.assets.length === 0 ? (
        <p className="px-4 py-8 text-center text-sm text-slate-500">ยังไม่ได้เลือกข้อมูล</p>
      ) : (
        <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
          {basket.assets.map((asset) => (
            <div key={asset.id} className="flex items-start gap-2 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-slate-900">{asset.display_name}</p>
                <p className="mt-1 truncate text-xs text-slate-500">{asset.entity_type}</p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8 shrink-0"
                onClick={() => basket.remove(asset.id)}
                aria-label={`นำ ${asset.display_name} ออกจากรายการ`}
                title="นำออก"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
          ))}
        </div>
      )}
      <div className="border-t border-slate-200 p-4">
        <Button asChild className="w-full" disabled={basket.assets.length === 0}>
          <Link to={basket.assets.length ? "/requests/new" : "/catalog"}>
            สร้างคำร้อง <ArrowRight className="h-4 w-4" />
          </Link>
        </Button>
      </div>
    </aside>
  );
}
