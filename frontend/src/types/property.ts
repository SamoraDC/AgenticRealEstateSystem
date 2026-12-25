export type ApiMode = 'mock' | 'real';
export type SortOrder = 'cheapest' | 'largest' | 'newest';

export interface Contact {
  name: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
}

/** A rental listing. `null` always means that the listing does not say. */
export interface Property {
  id: string;
  formattedAddress: string;
  addressLine1: string;
  addressLine2: string | null;
  city: string;
  state: string;
  zipCode: string | null;
  county: string | null;
  latitude: number | null;
  longitude: number | null;
  propertyType: string | null;
  price: number | null;
  bedrooms: number | null;
  bathrooms: number | null;
  squareFootage: number | null;
  lotSize: number | null;
  yearBuilt: number | null;
  status: string;
  listedDate: string | null;
  daysOnMarket: number | null;
  availableFrom: string | null;
  leaseMonths: number | null;
  mlsName: string | null;
  mlsNumber: string | null;
  listingAgent: Contact | null;
  listingOffice: Contact | null;
  description: string | null;
  amenities: string[] | null;
  petPolicy: string | null;
  utilitiesIncluded: string[] | null;
  source: 'catalogue' | 'rentcast';
}

/** Filters as they appear in the address bar, so every value is text. */
export interface SearchFilters {
  city?: string;
  state?: string;
  minPrice?: string;
  maxPrice?: string;
  minBedrooms?: string;
  minBathrooms?: string;
  minSquareFootage?: string;
  maxSquareFootage?: string;
  propertyType?: string;
  pets?: string;
  amenities?: string[];
}

export interface PropertyPage {
  items: Property[];
  total: number;
  offset: number;
  notChecked: string[];
}

export interface ModeStatus {
  available: boolean;
  areas: string[];
  usage: { month: string; requests: number; limit: number } | null;
}

export interface Health {
  defaultMode: ApiMode;
  modes: Record<ApiMode, ModeStatus>;
  models: string[];
  nextModel: string;
  dashboard: boolean;
}
