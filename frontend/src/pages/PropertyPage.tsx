import { ArrowLeft, CalendarPlus, ExternalLink, MessageCircle } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';
import { Loading, Problem } from '@/components/Feedback';
import { Rent } from '@/components/PropertyCard';
import { useApp } from '@/context/AppContext';
import { useChat } from '@/context/ChatContext';
import { api, codeOf } from '@/services/api';
import type { Contact, Property } from '@/types/property';
import { area, capital, date, label, place, summary } from '@/utils/format';

export default function PropertyPage() {
  const { t, mode } = useApp();
  const { id = '' } = useParams();
  const [listing, setListing] = useState<Property | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setListing(null);
    setError(null);
    api.property(mode, id, controller.signal).then(setListing, (failure) => {
      if (!controller.signal.aborted) setError(codeOf(failure));
    });
    return () => controller.abort();
  }, [mode, id]);

  return (
    <div className="space-y-6">
      <Link to="/" className="link inline-flex items-center gap-2 text-sm">
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t.common.backToSearch}
      </Link>
      {error ? <Problem code={error} /> : listing ? <Listing listing={listing} /> : <Loading />}
    </div>
  );
}

function Listing({ listing }: { listing: Property }) {
  const { t, language } = useApp();
  const { talkAbout } = useChat();
  const l = t.listing;
  const contacts = [listing.listingAgent, listing.listingOffice].filter(
    (contact): contact is Contact => Boolean(contact?.name || contact?.phone || contact?.email),
  );

  const today = new Date().toISOString().slice(0, 10);
  const availability =
    listing.availableFrom &&
    (listing.availableFrom <= today
      ? l.availableNow
      : l.availableFrom(date(listing.availableFrom, language, 'year')));

  const facts: [string, string | null][] = [
    [l.rooms, summary({ ...listing, squareFootage: null }, language).join(', ')],
    [l.size, listing.squareFootage && area(listing.squareFootage, language)],
    [l.type, listing.propertyType && capital(label('types', listing.propertyType, language))],
    [l.pets, listing.petPolicy && capital(label('pets', listing.petPolicy, language))],
    [l.availability, availability],
    [l.lease, listing.leaseMonths && l.months(listing.leaseMonths)],
    [
      l.utilities,
      listing.utilitiesIncluded &&
        listing.utilitiesIncluded.map((code) => label('utilities', code, language)).join(', '),
    ],
    [l.built, listing.yearBuilt && String(listing.yearBuilt)],
    [l.lot, listing.lotSize && area(listing.lotSize, language)],
    [l.listed, listing.listedDate && date(listing.listedDate, language, 'year')],
    ['MLS', listing.mlsNumber],
  ].map(([name, value]) => [String(name), value ? String(value) : null]);

  return (
    <>
      <div className="card flex flex-wrap items-end justify-between gap-6 p-6">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">{listing.addressLine1}</h1>
          <p className="mt-1 text-secondary-600">{place(listing)}</p>
          <p className="mt-4 text-2xl">
            <Rent listing={listing} />
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={() => talkAbout(listing, 'listing')} className="btn-primary">
            <MessageCircle className="h-4 w-4" aria-hidden />
            {l.ask}
          </button>
          <button type="button" onClick={() => talkAbout(listing, 'visit')} className="btn-secondary">
            <CalendarPlus className="h-4 w-4" aria-hidden />
            {l.requestVisit}
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-6">
          <h2 className="mb-4 text-lg font-semibold">{l.facts}</h2>
          <dl className="divide-y divide-secondary-100 text-sm">
            {facts.map(([name, value]) => (
              <div key={name} className="flex justify-between gap-6 py-2">
                <dt className="text-secondary-600">{name}</dt>
                <dd className={`text-right ${value ? 'font-medium' : 'text-secondary-500'}`}>
                  {value ?? t.common.notInformed}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <div className="space-y-6">
          <section className="card p-6">
            <h2 className="mb-4 text-lg font-semibold">{l.amenities}</h2>
            {listing.amenities ? (
              <ul className="flex flex-wrap gap-2 text-sm">
                {listing.amenities.map((code) => (
                  <li key={code} className="rounded-full bg-secondary-100 px-3 py-1">
                    {capital(label('amenities', code, language))}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-secondary-500">{capital(t.common.notInformed)}</p>
            )}
          </section>
          {listing.description && (
            <section className="card p-6">
              <h2 className="mb-4 text-lg font-semibold">{l.description}</h2>
              <p className="whitespace-pre-line text-sm">{listing.description}</p>
            </section>
          )}
          {contacts.length > 0 && (
            <section className="card space-y-3 p-6 text-sm">
              <h2 className="text-lg font-semibold">{l.contact}</h2>
              {contacts.map((contact) => (
                <p key={`${contact.name}${contact.phone}`}>
                  {[contact.name, contact.phone, contact.email].filter(Boolean).join(' · ')}
                </p>
              ))}
            </section>
          )}
          {/* The coordinates of the demo catalogue are as fictitious as its addresses */}
          {listing.source === 'rentcast' && (
            <a
              href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(listing.formattedAddress)}`}
              target="_blank"
              rel="noreferrer"
              className="link inline-flex items-center gap-2 text-sm"
            >
              <ExternalLink className="h-4 w-4" aria-hidden />
              {l.map}
            </a>
          )}
        </div>
      </div>
    </>
  );
}
