/** Pike Textiles brand bar for the customer pages (chat and contact form). */
export function CustomerBrand() {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-thread pb-4">
      <img src="./brand/pike-logo-tagline.png" alt="Pike Textiles, Sampling Solutions" className="h-12 w-auto sm:h-14" />
      <span className="hidden rounded-full bg-linen px-3 py-1 text-[12px] text-ink-soft sm:inline">Interview prototype · synthetic data</span>
    </div>
  )
}

export function BrandCredit() {
  return (
    <p className="text-[11.5px] text-ink-soft">
      The Pike Textiles name and logo belong to Pike Textiles and are used here only for a University of Suffolk KTP interview prototype.
    </p>
  )
}
