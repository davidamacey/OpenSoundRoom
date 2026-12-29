/** The wire types by name; `schema.d.ts` is generated from the contract. */
import type { components } from './schema';

type Schemas = components['schemas'];

export type Operations = Schemas['Operations'];
export type Operation = Schemas['Operation'];
export type OperationModel = Schemas['OperationModel'];
export type SoundOperation = Schemas['ModelInfo']['operations'][number];
export type MusicRequest = Schemas['MusicRequest'];
export type SoundEffectRequest = Schemas['SoundEffectRequest'];
export type AudioFormat = Schemas['SoundEffectParams']['format'];
export type MusicParams = Schemas['MusicParams'];
export type SoundDraft = Schemas['Draft'];
export type DraftPage = Schemas['DraftPage'];
export type LibraryItem = Schemas['LibraryItem'];
export type LibraryPage = Schemas['LibraryPage'];
export type LibrarySource = LibraryItem['source'];
export type SessionState = Schemas['SessionState'];
export type SessionStarted = Schemas['SessionStarted'];
export type Job = Schemas['Job'];
export type JobStatus = Job['status'];
export type JobAccepted = Schemas['JobAccepted'];
export type HistoryJob = Schemas['HistoryJob'];
export type JobPage = Schemas['JobPage'];
export type Output = Schemas['Output'];
export type ModelInfo = Schemas['ModelInfo'];
export type Models = Schemas['Models'];
export type LicenceText = Schemas['LicenceText'];
export type Download = Schemas['Download'];
export type Preferences = Schemas['Preferences'];
export type PreferencesChange = Schemas['PreferencesChange'];
export type LibrarySourceState = Schemas['LibrarySourceState'];
export type Storage = Schemas['Storage'];
export type Refusal = Schemas['ErrorBody'];
