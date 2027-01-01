import { apiClient } from '../lib/apiClient';
import { CLINICAL } from '../lib/api';
import type {
  AlertFrequency,
  ClinicalTrial,
  ConsentForm,
  ManagedTrial,
  RecentObservation,
  SeverityLevel,
  TrialStatus,
  Referral,
  PaginatedResponse,
  ScreeningAnswers,
  ScreeningResult,
  TrialOverview,
  TrialPhase,
  TrialPage,
} from '../types/db';
import type { ExperienceReview, ReviewInput, ReviewList, TrialRelated } from '../types/blocks';

export interface TrialFilters {
  search?: string;
  disease?: string;
  phase?: string;
  status?: string;
  location?: string;
  sponsor?: string;
  page?: number;
  limit?: number;
  sort_by?: string;
  eligibleForMe?: boolean;
  saved?: boolean;
  topic?: string; // the slug of a topic
  onVoche?: boolean; // only trials whose team is on VOCHE, not the imported ones
}

export const trialService = {

  async getTrials(filters: TrialFilters = {}): Promise<ClinicalTrial[]> {
    return (await trialService.getTrialPage(filters)).items ?? [];
  },

  async getTrialPage(filters: TrialFilters = {}): Promise<PaginatedResponse<ClinicalTrial>> {
    const urlParams = new URLSearchParams();
    
    if (filters.search) urlParams.append('keyword', filters.search);
    if (filters.disease && filters.disease !== 'all') urlParams.append('disease_areas', filters.disease);
    if (filters.phase && filters.phase !== 'all') urlParams.append('phases', filters.phase);
    if (filters.status && filters.status !== 'all') urlParams.append('statuses', filters.status);
    if (filters.location) urlParams.append('location', filters.location);
    if (filters.sponsor) urlParams.append('sponsor', filters.sponsor);
    
    if (filters.page) urlParams.append('page', String(filters.page));
    if (filters.limit) urlParams.append('limit', String(filters.limit));
    if (filters.sort_by) urlParams.append('sort_by', filters.sort_by);
    if (filters.eligibleForMe) urlParams.append('eligible_for_me', 'true');
    if (filters.saved) urlParams.append('saved', 'true');
    if (filters.onVoche) urlParams.append('on_voche', 'true');
    if (filters.topic) urlParams.append('topic', filters.topic);

    const response = await apiClient.get<PaginatedResponse<ClinicalTrial>>(
      CLINICAL.TRIALS,
      { params: urlParams }
    );
    return response.data;
  },

  async getOverview(): Promise<TrialOverview> {
    return (await apiClient.get<TrialOverview>(CLINICAL.TRIAL_OVERVIEW)).data;
  },

  async getById(id: string): Promise<TrialPage> {
    const response = await apiClient.get<TrialPage>(CLINICAL.TRIAL_BY_ID(id));
    return response.data;
  },

  async getRelated(trialId: string): Promise<TrialRelated> {
    return (await apiClient.get<TrialRelated>(CLINICAL.TRIAL_RELATED(trialId))).data;
  },

  async getReviews(trialId: string, limit: number, offset: number): Promise<ReviewList> {
    return (await apiClient.get<ReviewList>(CLINICAL.TRIAL_REVIEWS(trialId), { params: { limit, offset } })).data;
  },

  async createReview(trialId: string, review: ReviewInput): Promise<ExperienceReview> {
    return (await apiClient.post<ExperienceReview>(CLINICAL.TRIAL_REVIEWS(trialId), review)).data;
  },

  async screenEligibility(trialId: string, answers: ScreeningAnswers): Promise<ScreeningResult> {
    const response = await apiClient.post<ScreeningResult>(CLINICAL.SCREEN(trialId), answers);
    return response.data;
  },

  async expressInterest(trialId: string, message?: string): Promise<void> {
    await apiClient.post(CLINICAL.INTEREST(trialId), { message });
  },

  async referPatient(trialId: string, patientEmail: string, clinicalNotes?: string): Promise<Referral> {
    const response = await apiClient.post<Referral>(CLINICAL.REFER(trialId), {
      patient_email: patientEmail,
      clinical_notes: clinicalNotes || undefined,
    });
    return response.data;
  },

  async getSentReferrals(): Promise<Referral[]> {
    return (await apiClient.get<Referral[]>(CLINICAL.REFERRALS_SENT)).data;
  },

  async getReceivedReferrals(): Promise<Referral[]> {
    return (await apiClient.get<Referral[]>(CLINICAL.REFERRALS_RECEIVED)).data;
  },

  async respondToReferral(referralId: string, action: 'accept' | 'decline'): Promise<Referral> {
    return (await apiClient.patch<Referral>(CLINICAL.REFERRAL_RESPOND(referralId), { action })).data;
  },

  async getConsentForm(referralId: string): Promise<ConsentForm> {
    return (await apiClient.get<ConsentForm>(CLINICAL.REFERRAL_CONSENT(referralId))).data;
  },

  async signConsent(referralId: string, version: string, signedName: string): Promise<Referral> {
    return (await apiClient.post<Referral>(CLINICAL.REFERRAL_CONSENT(referralId), {
      version,
      signed_name: signedName,
      agreed: true,
    })).data;
  },

  async selfEnroll(trialId: string): Promise<Referral> {
    return (await apiClient.post<Referral>(CLINICAL.ENROLL(trialId))).data;
  },

  async getManagedTrials(): Promise<ManagedTrial[]> {
    return (await apiClient.get<ManagedTrial[]>(CLINICAL.MANAGED_TRIALS)).data;
  },

  async changeTrialStatus(trialId: string, status: TrialStatus): Promise<void> {
    await apiClient.patch(CLINICAL.TRIAL_STATUS(trialId), { status });
  },

  async getRecentObservations(): Promise<RecentObservation[]> {
    return (await apiClient.get<RecentObservation[]>(CLINICAL.RECENT_OBSERVATIONS)).data;
  },

  async createObservation(trialId: string, summary: string, severity: SeverityLevel): Promise<void> {
    await apiClient.post(CLINICAL.OBSERVATIONS, { trial_id: trialId, summary, severity_level: severity });
  },

  async createAlert(alert: {
    disease_area?: string;
    location?: string;
    phase?: TrialPhase;
    alert_frequency: AlertFrequency;
  }): Promise<void> {
    await apiClient.post(CLINICAL.ALERTS, alert);
  },
};