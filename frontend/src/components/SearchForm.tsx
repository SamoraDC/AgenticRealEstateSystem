import { Search, SlidersHorizontal } from 'lucide-react';
import type { FormEvent, ReactNode } from 'react';
import Input from '@/components/Input';
import { useApp } from '@/context/AppContext';
import { t } from '@/texts';
import type { SearchFilters } from '@/types/property';
import { amenityCodes, capital, label, propertyTypes } from '@/utils/format';

interface Props {
  filters: SearchFilters;
  onSearch: (filters: URLSearchParams) => void;
}

const EXTRA: (keyof SearchFilters)[] = [
  'state',
  'minSquareFootage',
  'maxSquareFootage',
  'pets',
  'amenities',
];

/** The address bar keeps the filters. This form only edits them. */
export default function SearchForm({ filters, onSearch }: Props) {
  const { mode, health } = useApp();
  const f = t.filters;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const chosen = new URLSearchParams();
    for (const [name, value] of new FormData(event.currentTarget)) {
      if (typeof value === 'string' && value.trim()) chosen.append(name, value.trim());
    }
    onSearch(chosen);
  }

  const count = (name: 'minBedrooms' | 'minBathrooms', text: string) => (
    <Field text={text}>
      <select name={name} defaultValue={filters[name] ?? ''} className="field">
        <option value="">{f.any}</option>
        {[1, 2, 3, 4].map((number) => (
          <option key={number} value={number}>
            {f.atLeast(number)}
          </option>
        ))}
      </select>
    </Field>
  );
  const range = (low: keyof SearchFilters, high: keyof SearchFilters, text: string) => (
    <fieldset>
      <legend className="label">{text}</legend>
      <div className="grid grid-cols-2 gap-2">
        {([[low, f.from], [high, f.to]] as const).map(([name, hint]) => (
          <Input
            key={name}
            name={name}
            type="number"
            min="0"
            step="any"
            needs={f.needs.number}
            placeholder={hint}
            aria-label={`${text}, ${hint}`}
            defaultValue={filters[name]}
          />
        ))}
      </div>
    </fieldset>
  );

  return (
    <form onSubmit={submit} className="card space-y-4 p-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        <Field text={f.place} className="sm:col-span-2">
          <Input
            name="city"
            list="areas"
            required={mode === 'real'}
            maxLength={120}
            needs={f.needs.place}
            placeholder={f.placeHint[mode]}
            defaultValue={filters.city}
          />
          <datalist id="areas">
            {health?.modes[mode].areas.map((area) => <option key={area} value={area} />)}
          </datalist>
        </Field>
        <Field text={f.type}>
          <select name="propertyType" defaultValue={filters.propertyType ?? ''} className="field">
            <option value="">{f.any}</option>
            {propertyTypes.map((type) => (
              <option key={type} value={type}>
                {capital(label('types', type))}
              </option>
            ))}
          </select>
        </Field>
        {count('minBedrooms', f.bedrooms)}
        {count('minBathrooms', f.bathrooms)}
        {range('minPrice', 'maxPrice', f.rent)}
      </div>

      <details open={EXTRA.some((name) => filters[name]?.length)}>
        <summary className="link inline-flex cursor-pointer items-center gap-2 rounded text-sm">
          <SlidersHorizontal className="h-4 w-4" aria-hidden />
          {f.more}
        </summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {range('minSquareFootage', 'maxSquareFootage', f.size)}
          <Field text={f.pets}>
            <select name="pets" defaultValue={filters.pets ?? ''} className="field">
              <option value="">{f.any}</option>
              <option value="dog">{f.dog}</option>
              <option value="cat">{f.cat}</option>
            </select>
          </Field>
        </div>
        <fieldset className="mt-4">
          <legend className="label">{f.amenities}</legend>
          <div className="grid gap-2 text-sm sm:grid-cols-3 lg:grid-cols-5">
            {amenityCodes.map((code) => (
              <label key={code} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  name="amenities"
                  value={code}
                  defaultChecked={filters.amenities?.includes(code)}
                  className="h-4 w-4 rounded border-secondary-300"
                />
                {capital(label('amenities', code))}
              </label>
            ))}
          </div>
        </fieldset>
      </details>

      <div className="flex flex-wrap gap-3">
        <button type="submit" className="btn-primary px-6">
          <Search className="h-4 w-4" aria-hidden />
          {f.search}
        </button>
        {Object.keys(filters).length > 0 && (
          <button
            type="button"
            onClick={() => onSearch(new URLSearchParams())}
            className="btn-secondary"
          >
            {f.clear}
          </button>
        )}
      </div>
    </form>
  );
}

function Field({ text, className, children }: { text: string; className?: string; children: ReactNode }) {
  return (
    <label className={className}>
      <span className="label">{text}</span>
      {children}
    </label>
  );
}
