import { CalendarPlus, MapPin, MessageCircle } from 'lucide-react';
import { Link } from 'react-router';
import { useApp } from '@/context/AppContext';
import { useChat } from '@/context/ChatContext';
import type { Property } from '@/types/property';
import { capital, label, money, place, summary } from '@/utils/format';

const AMENITIES_SHOWN = 4;

export function Rent({ listing, className = '' }: { listing: Property; className?: string }) {
  const { t, language } = useApp();
  if (listing.price === null) return <span className={className}>{t.listing.noPrice}</span>;
  return (
    <span className={className}>
      <strong>{money(listing.price, language)}</strong>{' '}
      <small className="font-normal text-secondary-600">{t.listing.perMonth}</small>
    </span>
  );
}

export default function PropertyCard({ listing }: { listing: Property }) {
  const { t, language } = useApp();
  const { talkAbout } = useChat();
  const amenities = listing.amenities ?? [];
  const more = amenities.length - AMENITIES_SHOWN;

  return (
    <article className="card flex flex-col p-5 transition-shadow hover:shadow-medium">
      <div className="mb-3 flex items-start justify-between gap-3">
        <Rent listing={listing} className="text-xl" />
        {listing.propertyType && (
          <span className="rounded-full bg-secondary-100 px-2.5 py-1 text-xs font-medium text-secondary-700">
            {capital(label('types', listing.propertyType, language))}
          </span>
        )}
      </div>
      <h3 className="font-semibold">
        <Link to={`/properties/${encodeURIComponent(listing.id)}`} className="hover:underline">
          {listing.addressLine1}
        </Link>
      </h3>
      <p className="mt-1 flex items-center gap-1 text-sm text-secondary-600">
        <MapPin className="h-4 w-4 shrink-0" aria-hidden />
        {place(listing)}
      </p>
      <p className="mt-3 text-sm">{summary(listing, language).join(' · ')}</p>
      <p className="mb-4 mt-2 text-sm text-secondary-600">
        {[
          ...amenities.slice(0, AMENITIES_SHOWN).map((code) => label('amenities', code, language)),
          ...(more > 0 ? [`+${more}`] : []),
        ].join(', ')}
      </p>
      <div className="mt-auto grid grid-cols-2 gap-2">
        <button type="button" onClick={() => talkAbout(listing, 'listing')} className="btn-primary px-2">
          <MessageCircle className="h-4 w-4" aria-hidden />
          {t.listing.ask}
        </button>
        <button type="button" onClick={() => talkAbout(listing, 'visit')} className="btn-secondary px-2">
          <CalendarPlus className="h-4 w-4" aria-hidden />
          {t.listing.visit}
        </button>
      </div>
    </article>
  );
}
