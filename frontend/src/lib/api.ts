import { createHttpClient, unwrapList, safeImageUrl, ApiError } from './http.mjs';
import { readAccessToken, profileFromLogin } from './auth-session.mjs';
import type { Taxon, Occurrence, User, Role, Status, PendingPhoto, PhotoMetadata, EthnoSurvey, Measurement } from '../types';
import { bundleForm, bundlePath, recordPayload, taxonPayload, normalizeMorphology, normalizeParticipants, fromFields, sourceFields, normalizeEthnoSurvey, ethnoSurveyPayload } from './record-contract.mjs';

export const config = {
  demo: import.meta.env.VITE_DATA_MODE === 'demo',
  baseUrl: import.meta.env.VITE_API_BASE_URL || '/api',
  loginPath: import.meta.env.VITE_LOGIN_PATH || '/auth/login-json',
  occurrencesPath: import.meta.env.VITE_OCCURRENCES_LIST_PATH ?? '/occurrences',
  curatePath: import.meta.env.VITE_CURATE_PATH ?? '/occurrences/{id}/curation',
  curationQueuePath: import.meta.env.VITE_CURATION_QUEUE_PATH ?? '/curation/queue',
  usersPath: import.meta.env.VITE_USERS_PATH ?? '/users',
  userUpdatePath: import.meta.env.VITE_USER_UPDATE_PATH ?? '/users/{id}',
  refreshPath: import.meta.env.VITE_REFRESH_PATH || '',
  mePath: import.meta.env.VITE_ME_PATH ?? '/auth/me',
  recordBundlePath: import.meta.env.VITE_RECORD_BUNDLE_PATH ?? '/record-bundles/{id}',
  taxonBundlePath: import.meta.env.VITE_TAXON_BUNDLE_PATH ?? '/taxon-bundles/{id}',
  mediaBundlePath: import.meta.env.VITE_MEDIA_BUNDLE_PATH ?? '/occurrences/{id}/media-bundle',
};
export const http = createHttpClient({ baseUrl: config.baseUrl, refreshPath: config.refreshPath,
  onSessionExpired: () => window.dispatchEvent(new Event('macromicetos-session-expired')) });
const id = (value: unknown) => String(value ?? '');
const status = (value: unknown): Status => ({ verified: 'verified', approved: 'verified', verificado: 'verified', pending: 'pending', rejected: 'rejected' } as Record<string, Status>)[String(value).toLowerCase()] || 'unknown';
const coordinate = (value: unknown, limit: number) => {
  if (value == null || value === '') return null;
  const n = Number(value); return Number.isFinite(n) && Math.abs(n) <= limit ? n : null;
};
function normalizePhoto(raw: any): PhotoMetadata {
  return { id: id(raw.media_id), url: safeImageUrl(raw.source_url || raw.access_uri || raw.url || raw.image_url) || '',
    photoType: raw.photo_type, fileName: raw.file_name, photographer: raw.photographer,
    rightsHolder: raw.rights_holder, license: raw.license, mimeFormat: raw.mime_format,
    sourceUrl: raw.source_url, blurScore: raw.blur_score, qcPassed: raw.qc_passed,
    credits: normalizeParticipants((raw.credits || []).map((credit: any) => ({ ...credit, party_role: credit.credit_role || credit.party_role }))) };
}
export function normalizeTaxon(raw: any): Taxon {
  if (!raw || typeof raw !== 'object') throw new ApiError('El servidor no devolvió la ficha taxonómica guardada.');
  raw = raw.taxon ? { ...raw.taxon, ...raw, taxon: undefined } : raw;
  const key = id(raw.taxonID || raw.taxon_id || raw.id);
  if (!key) throw new ApiError('Un taxón llegó sin identificador. Revisa el contrato de la API.');
  return { id: key, scientificName: raw.scientificName || raw.scientific_name || 'Sin identificación',
    commonName: raw.commonName_es || raw.common_name_es || raw.common_name || '', kingdom: raw.kingdom || '',
    phylum: raw.phylum || '', className: raw.class || raw.class_ || '', order: raw.order || raw.order_ || '', family: raw.family || '',
    genus: raw.genus || '', remarks: raw.taxonRemarks || raw.taxon_remarks || raw.remarks || '',
    ownerId: raw.owner_id, rank: raw.taxon_rank || raw.taxonRank || 'species', specificEpithet: raw.specific_epithet || raw.species || '', externalTaxonId: raw.external_taxon_id || raw.externalTaxonID || '',
    morphology: normalizeMorphology(raw.morphology || raw.morphology_facts || []),
    participants: normalizeParticipants(raw.participants), sources: (raw.sources || []).map((s: any) => fromFields(s, sourceFields)),
    knowledge: (raw.knowledge || []).map(normalizeEthnoSurvey) as EthnoSurvey[],
    image: safeImageUrl(raw.image || raw.image_url), status: status(raw.status),
    occurrenceCount: raw.occurrence_count == null && raw.occurrenceCount == null ? undefined : Number(raw.occurrence_count ?? raw.occurrenceCount) };
}
export function normalizeOccurrence(raw: any): Occurrence {
  if (!raw || typeof raw !== 'object') throw new ApiError('El servidor no devolvió el hallazgo guardado.');
  raw = raw.occurrence ? { ...raw.occurrence, ...raw, occurrence: undefined } : raw;
  const location = raw.event?.location || raw.location || {};
  const key = id(raw.occurrence_id || raw.id);
  if (!key) throw new ApiError('La ocurrencia llegó sin identificador.');
  return { id: key, ownerId: id(raw.owner_id || raw.user_id) || undefined, createdById: id(raw.created_by_id) || undefined, taxonId: id(raw.taxon_id || raw.taxon?.taxonID || raw.taxon?.taxon_id),
    eventId: id(raw.event_id || raw.event?.event_id), author: raw.identified_by || '',
    date: raw.date_identified || '',
    department: location.state_province || '', locality: location.locality || location.municipality || '',
    lat: coordinate(location.decimal_latitude, 90), lng: coordinate(location.decimal_longitude, 180),
    substrate: raw.substrate || '', habitat: location.habitat || '', remarks: raw.occurrence_remarks || '',
    status: status(raw.status), reviewNote: raw.review_note,
    country: location.country || '', municipality: location.municipality || '', locationId: location.location_id,
    uncertaintyM: location.coordinate_uncertainty_m == null ? null : Number(location.coordinate_uncertainty_m), elevationM: location.elevation_m == null ? null : Number(location.elevation_m), locationRemarks: location.location_remarks || '',
    eventType: raw.event?.event_type || '', fieldNumber: raw.event?.field_number || '', eventDate: raw.event?.event_date || raw.event_date?.slice(0, 10) || '',
    recordedBy: raw.recorded_by || raw.event?.recorded_by || '', samplingProtocol: raw.event?.sampling_protocol || '', samplingEffort: raw.event?.sampling_effort || '', eventRemarks: raw.event?.event_remarks || '',
    basisOfRecord: raw.basis_of_record || '', externalOccurrenceId: raw.external_occurrence_id || '', occurrenceDate: raw.event_date || '',
    morphology: normalizeMorphology(raw.morphology || raw.morphology_facts || []), participants: normalizeParticipants(raw.participants),
    photos: (raw.multimedia || []).map(normalizePhoto),
    images: (raw.multimedia || []).map((m: any) => safeImageUrl(m.source_url || m.access_uri || m.url || m.image_url)).filter(Boolean),
    measurements: (raw.measurements || []).map((m: any): Measurement => {
      const measurement: Measurement = { type: m.measurement_type, value: String(m.measurement_value ?? ''), unit: m.measurement_unit ?? '', method: m.measurement_method ?? '', remarks: m.measurement_remarks ?? '' };
      const measurementId = id(m.measurement_id || m.id);
      if (measurementId) measurement.id = measurementId;
      return measurement;
    }),
  };
}
export function normalizeUser(raw: any): User {
  const roles: Role[] = ['viewer', 'analyst', 'curator', 'admin'];
  const incoming = raw.role || raw.user_role;
  return { id: id(raw.user_web_id || raw.user_id || raw.id || raw.sub), email: raw.email || '',
    name: raw.party?.display_name || raw.name || [raw.first_name, raw.last_name].filter(Boolean).join(' ') || raw.email || 'Mi cuenta',
    role: roles.includes(incoming) ? incoming : 'viewer' };
}
export const api = {
  async taxa(search = '') {
    const items: Taxon[] = [];
    const limit = 1000;
    for (let offset = 0; ;) {
      const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (search) params.set('search', search);
      const data = await http.request(`/taxa?${params.toString()}`);
      const page = unwrapList(data).map(normalizeTaxon);
      items.push(...page);
      const total = Number((data as any)?.total ?? items.length);
      offset += page.length;
      if (!page.length || offset >= total) break;
    }
    return items;
  },
  async taxon(taxonId: string) { return normalizeTaxon(await http.request(`/taxa/${encodeURIComponent(taxonId)}`)); },
  async taxonOccurrences(taxonId: string) {
    return unwrapList(await http.request(`/taxa/${encodeURIComponent(taxonId)}/occurrences`)).map(normalizeOccurrence);
  },
  async occurrences(limit = 200, offset = 0, ownerId = '') {
    if (!config.occurrencesPath) return { items: [] as Occurrence[], total: 0 };
    const path = config.occurrencesPath;
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (ownerId) params.set('owner_id', ownerId);
    const data = await http.request(`${path}${path.includes('?') ? '&' : '?'}${params.toString()}`);
    const items = unwrapList(data).map(normalizeOccurrence);
    return { items, total: Number((data as any)?.total ?? items.length) };
  },
  async occurrence(occurrenceId: string) { return normalizeOccurrence(await http.request(`/occurrences/${encodeURIComponent(occurrenceId)}`)); },
  async ethnoSurveys(taxonId?: string) {
    const path = `/ethno-surveys${taxonId ? `?taxon_id=${encodeURIComponent(taxonId)}` : ''}`;
    return unwrapList(await http.request(path)).map(normalizeEthnoSurvey) as EthnoSurvey[];
  },
  async curationQueue(status: Exclude<Status, 'unknown'> = 'pending') {
    if (!config.curationQueuePath) throw new ApiError('El backend debe definir la cola de curaduría.');
    const path = config.curationQueuePath;
    const data = await http.request(`${path}${path.includes('?') ? '&' : '?'}status=${encodeURIComponent(status)}`);
    return { total: Number(data?.total ?? 0), items: unwrapList(data).map(normalizeOccurrence) };
  },
  async users() { return config.usersPath ? unwrapList(await http.request(config.usersPath)).map(normalizeUser) : []; },
  async updateUserRole(userId: string, role: Role) {
    if (!config.userUpdatePath) throw new ApiError('El backend debe definir la actualización de roles.');
    return http.request(config.userUpdatePath.replace('{id}', encodeURIComponent(userId)), { method: 'PATCH', body: { role } });
  },
  async login(email: string, password: string): Promise<User> {
    http.setTokens();
    try {
      const data = await http.request(config.loginPath, { method: 'POST', body: { email: email.trim(), password }, auth: false });
      const token = data?.access_token || data?.accessToken || data?.token;
      const claims = readAccessToken(token);
      http.setTokens(token, data.refresh_token || data.refreshToken || '');
      const profile = config.mePath ? await http.request(config.mePath) : data.userProfile || data.user || data.profile;
      // The server validates credentials and signs the JWT. No user-selected role or stored profile is accepted.
      const user = normalizeUser(profileFromLogin(claims, profile, email.trim()));
      readAccessToken(token); // A slow profile request must not establish an already expired session.
      return { ...user, expiresAt: claims.expiresAt };
    } catch (error) {
      http.setTokens();
      throw error;
    }
  },
  register(body: { email: string; password: string; first_name: string; last_name: string }) {
    return http.request('/auth/register', { method: 'POST', body, auth: false });
  },
  resetPassword(body: { email: string; code: string; new_password: string }) {
    return http.request('/auth/reset-password', { method: 'POST', body, auth: false });
  },
  async createTaxon(taxon: Taxon) {
    if (config.taxonBundlePath) {
      return normalizeTaxon(await http.request(bundlePath(config.taxonBundlePath, taxon.id, 'fichas taxonómicas'), { method: 'PUT', body: taxonPayload(taxon) }));
    }
    if ([taxon.morphology, taxon.sources, taxon.participants].some(items => items?.length)) {
      throw new ApiError('El guardado completo de morfología, fuentes y participantes requiere habilitar el contrato de ficha completa.');
    }
    const { taxon_id: _clientId, ...body } = taxonPayload({ ...taxon, rank: taxon.rank || 'species' }).taxon;
    return normalizeTaxon(await http.request('/taxa', { method: 'POST', body }));
  },
  async saveEthnoSurvey(taxonId: string, survey: EthnoSurvey): Promise<EthnoSurvey> {
    return normalizeEthnoSurvey(await http.request(`/ethno-surveys/${encodeURIComponent(survey.id)}`, { method: 'PUT', body: ethnoSurveyPayload(taxonId, survey) }));
  },
  async deleteEthnoKnowledge(knowledgeId: string) {
    await http.request(`/ethno-surveys/knowledge/${encodeURIComponent(knowledgeId)}`, { method: 'DELETE' });
  },
  async saveOccurrence(o: Occurrence, photos: PendingPhoto[] = []) {
    return normalizeOccurrence(await http.request(bundlePath(config.recordBundlePath, o.id, 'hallazgos'), { method: 'PUT', body: bundleForm(recordPayload(o), photos) }));
  },
  async addPhotos(occurrenceId: string, photos: PendingPhoto[]): Promise<PhotoMetadata[]> {
    if (config.mediaBundlePath) {
      const saved = normalizeOccurrence(await http.request(bundlePath(config.mediaBundlePath, occurrenceId, 'fotografías'), { method: 'PUT', body: bundleForm({ occurrence_id: occurrenceId }, photos) }));
      return saved.photos || [];
    }
    const body = new FormData();
    for (const photo of photos) body.append('files', photo.file, photo.file.name);
    const saved = unwrapList(await http.request(`/occurrences/${encodeURIComponent(occurrenceId)}/photos`, { method: 'POST', body }));
    return saved.map(normalizePhoto);
  },
  curate(o: Occurrence, next: Status, note: string) {
    if (!config.curatePath) throw new ApiError('El endpoint de curaduría está pendiente de definición con el equipo backend.');
    return http.request(config.curatePath.replace('{id}', encodeURIComponent(o.id)), { method: 'PATCH', body: { status: next, review_note: note } });
  },
  upload(file: File, occurrenceId: string, photoType: string) {
    const body = new FormData(); body.append('files', file, file.name); body.append('photo_type', photoType);
    return http.request(`/occurrences/${encodeURIComponent(occurrenceId)}/photos`, { method: 'POST', body });
  },
};
