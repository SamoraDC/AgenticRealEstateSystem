interface TimeSlot {
  id: string;
  time: string;
  available: boolean;
}

export interface DaySlots {
  slots: TimeSlot[];
  timezone: string;
  /** Every day with a free hour, until the end of the calendar. */
  nextOpenDays: string[];
}

export interface AppointmentRequest {
  propertyId: string;
  clientName: string;
  clientEmail: string;
  clientPhone: string;
  preferredDate: string;
  preferredTime: string;
  message?: string;
  /** Conversation where the visit was prepared, so that the agents know about it. */
  sessionId?: string;
}

export interface Appointment {
  id: string;
  propertyId: string;
  propertyAddress: string;
  scheduledDate: string;
  scheduledTime: string;
  timezone: string;
  durationMinutes: number;
  status: 'pending' | 'confirmed' | 'cancelled' | 'completed';
}
