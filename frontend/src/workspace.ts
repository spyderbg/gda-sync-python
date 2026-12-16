// Application state shared by the layout and the views, and the actions that talk to the backend.
import { computed, reactive, ref, watch } from 'vue';
import { commonAction, plural, resourceAction, splitPath, viewSaves, type GdaCandidate } from './format';
import type { AppSettings, ChangePlan, MoveFolderList, MoveRequest, RenameKeyRequest, Asset, AssetSection, AssetUse, DeclarationKind, DeclarationOptions, LibraryResponse, MovieEncoder, MovieFormat, MovieOptions, RecreateMovieOptions, RestoreResult, RssFileDetails, RssResource, RssSyncHistory, RssSyncStatus, Session, SyncResult, View, ViewLayout, WorkspaceConfig } from './types';

const INVALID_SESSION = 'Invalid session. Reload the application.';
const RSS_POLL_MS = 1000;
export const LIBRARY_VIEWS: View[] = ['library', 'pending'];
export const PAGE_NAMES: Record<View, string> = {
  dashboard: 'Dashboard', library: 'Asset library', pending: 'Sync', rssSync: 'Sync in progress', history: 'Sync history', backups: 'Backups',
  settings: 'Workspace settings', globalSettings: 'Global settings', game: 'Play', gameTools: 'Tools', viewLayout: 'View layout', imageStudio: 'Image studio',
};

export const data = ref<LibraryResponse | null>(null);
/** The active workspace's GDA sync: whether it is running, and the summary of its latest report. */
export const rssSync = ref<RssSyncStatus | null>(null);
// The backend allows one active comparison per workspace.
export const activeSyncCount = computed(() => rssSync.value?.running ? 1 : 0);
/** What the loaded GDA sync report allows the sync views to show: none yet, only failed runs, or a result. */
export const reportState = computed<'unknown' | 'creating' | 'none' | 'failed' | 'ready'>(() => {
  const status = rssSync.value;
  if (!status) return 'unknown';
  if (status.summary) return 'ready';
  if (status.running) return 'creating';
  return status.reportPath ? 'failed' : 'none';
});
export const session = reactive({ token: '', version: '', platform: '' });
export const loadError = ref('');
export const stopped = ref(false);
export const busy = ref<'' | 'scan' | 'sync' | 'report' | 'settings' | 'shutdown' | 'delete-report' | 'restore' | 'declare' | 'remove' | 'move' | 'rename' | 'movie'>('');
/** What the GDA sync report resources being applied do, while busy is "sync" for them. */
export const applying = ref<ReturnType<typeof commonAction>>(null);
export const toast = ref<{ text: string; error?: boolean } | null>(null);

export const ui = reactive({
  view: 'dashboard' as View,
  category: 'all' as AssetSection | 'all',
  query: '',
  layout: 'grid' as 'grid' | 'list',
  /** The asset whose details dialog is open. */
  inspecting: null as string | null,
  /** GDA sync report resources whose action waits for confirmation. */
  resourceActions: null as RssResource[] | null,
  /** The GDA image each image resource waiting for confirmation is synced from, by row id. */
  resourceChoices: {} as Record<string, GdaCandidate>,
  help: false,
  shutdownConfirm: false,
  sidebarOpen: false,
});

export const config = computed(() => data.value?.config as WorkspaceConfig);
export const workspaces = computed(() => config.value?.workspaces || []);
/** The newest asset report of the active workspace, which the asset library shows, and its counts. */
export const assetReport = computed(() => data.value?.assetReport ?? null);
export const assetCount = computed(() => assetReport.value?.summary?.assets ?? 0);
export const totalSize = computed(() => assetReport.value?.summary?.size ?? 0);
/** The assets of a library section; a report from before version 6 counts only types, so its textures are its images. */
export const countSection = (section: AssetSection) => {
  const summary = assetReport.value?.summary;
  if (!summary) return 0;
  if (summary.sections) return summary.sections[section] ?? 0;
  return section === 'image' ? summary.types.texture ?? 0 : section === 'sequence' ? 0 : summary.types[section] ?? 0;
};
export const isLibraryView = computed(() => LIBRARY_VIEWS.includes(ui.view));

// Searching from any page shows the matching assets.
watch(() => ui.query, query => { if (query && !isLibraryView.value) ui.view = 'library'; });

let toastTimer: number | undefined;
watch(toast, value => {
  clearTimeout(toastTimer);
  if (value) toastTimer = window.setTimeout(() => { toast.value = null; }, value.error ? 9000 : 4500);
});

export function notify(text: string, isError = false) {
  toast.value = { text, error: isError };
}

function applySession(value: Session) {
  session.token = value.token;
  session.version = value.version;
  session.platform = value.platform;
}

function applyLibrary(library: LibraryResponse) {
  data.value = library;
  rssSync.value = library.rssSync;
}

// The GDA sync runs in a background process after a rescan: follow it, then report how it ended.
let rssTimer: number | undefined;
watch(rssSync, (status, previous) => {
  clearTimeout(rssTimer);
  if (status?.running) rssTimer = window.setTimeout(refreshRssSync, RSS_POLL_MS);
  else if (status && previous?.running && previous.workspaceId === status.workspaceId && status.lastRun) {
    const { lastRun, summary } = status;
    if (lastRun.state === 'failed') notify(`GDA sync failed: ${lastRun.error}`, true);
    else if (summary) notify(`GDA sync finished: ${summary.identical} in sync, ${summary.missing} missing, ${summary.different} different, ${summary.invalid} invalid, ${summary.supplementary ?? 0} supplementary.`);
  }
});

async function refreshRssSync() {
  try {
    rssSync.value = await getJSON<RssSyncStatus>('/api/rss-sync');
  } catch {
    rssTimer = window.setTimeout(refreshRssSync, RSS_POLL_MS * 3);
  }
}

async function getJSON<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: 'no-store' });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Request failed');
  return body as T;
}

export async function load(signal: AbortSignal) {
  try {
    const [value, library] = await Promise.all([getJSON<Session>('/api/session', signal), getJSON<LibraryResponse>('/api/library', signal)]);
    applySession(value);
    applyLibrary(library);
  } catch (e) {
    if ((e as Error).name !== 'AbortError') loadError.value = (e as Error).message;
  }
}

export async function api<T>(path: string, method = 'POST', body?: unknown): Promise<T> {
  const send = (token: string) => fetch(`/api/${path}`, {
    method,
    headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), 'x-gda-token': token },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  let response = await send(session.token);
  const readResponse = (reply: Response) => reply.json().catch(() => {
    throw new Error(`The server returned an invalid or empty response (HTTP ${reply.status} ${reply.statusText}).`);
  });
  let value = await readResponse(response);
  if (response.status === 403 && value.error === INVALID_SESSION) {
    // A backend restart rotates its token. Retry only a rejected, unapplied request.
    const sessionResponse = await fetch('/api/session', { cache: 'no-store' });
    if (sessionResponse.ok) {
      applySession(await sessionResponse.json());
      response = await send(session.token);
      value = await readResponse(response);
    }
  }
  if (!response.ok) throw new Error(value.error || 'Request failed');
  return value as T;
}

const navigationGuards = new Set<(view?: View) => boolean>();
export function registerNavigationGuard(guard: (view?: View) => boolean) {
  navigationGuards.add(guard);
  return () => { navigationGuards.delete(guard); };
}
const canNavigate = (view?: View) => [...navigationGuards].every(guard => guard(view));

export function navigate(view: View, category: AssetSection | 'all' = 'all') {
  if (view !== ui.view && !canNavigate(view)) return;
  applyNavigation(view, category);
}

function applyNavigation(view: View, category: AssetSection | 'all' = 'all') {
  ui.view = view;
  ui.category = category;
  ui.query = '';
  ui.inspecting = null;
  ui.sidebarOpen = false;
}

/** Show an asset of the dashboard, a GDA file, in the asset library: the game's assets with its name. */
export function inspect(asset: Asset) {
  if (!isLibraryView.value) navigate('library');
  ui.query = asset.name;
}

export async function rescan() {
  busy.value = 'scan';
  try {
    const library = await api<LibraryResponse>('scan');
    applyLibrary(library);
    notify('GDA sync started. The Sync page shows its report when it ends.');
  } catch (e) { notify((e as Error).message, true); } finally { busy.value = ''; }
}

/** Write a new asset report of the active workspace's game, which the asset library then shows. */
export async function generateAssetReport() {
  busy.value = 'report';
  try {
    const library = await api<LibraryResponse>('asset-report');
    applyLibrary(library);
    const summary = library.assetReport.summary;
    if (summary) notify(`Asset report generated: ${summary.assets} assets, ${summary.missing} missing, ${summary.invalid} invalid, ${summary.supplementary} supplementary.`);
  } catch (e) { notify((e as Error).message, true); } finally { busy.value = ''; }
}

/** What confirming a resource does: its action, or a sync for a missing image that a GDA image was chosen for. */
export const pendingAction = (row: RssResource) => resourceAction(row) ?? (ui.resourceChoices[row.id] ? 'sync' : null);

/** Ask to copy a GDA file of each "different" resource of the GDA sync report over the game resource: the chosen GDA
 * image of an image (choices, by row id), which can also sync a missing one, otherwise the closest GDA file. */
export function requestResourceSync(rows: RssResource[], choices: Record<string, GdaCandidate> = {}) {
  ui.resourceChoices = choices;
  ui.resourceActions = rows.filter(row => pendingAction(row) === 'sync');
}

/** Ask to apply the action of each resource of the GDA sync report that has one: sync a different resource, from its
 * chosen GDA image when it has one, remove the declarations of an invalid one, or delete a supplementary one. */
export function requestResourceActions(rows: RssResource[], choices: Record<string, GdaCandidate> = {}) {
  ui.resourceChoices = choices;
  ui.resourceActions = rows.filter(row => pendingAction(row));
}

export async function confirmResourceActions() {
  if (!ui.resourceActions) return;
  const rows = ui.resourceActions;
  // The GDA image each image is synced from, by row id.
  const gdaFiles = Object.fromEntries(rows.filter(row => ui.resourceChoices[row.id]).map(row => [row.id, ui.resourceChoices[row.id].absolutePath]));
  const actions = new Set(rows.map(pendingAction));
  ui.resourceActions = null;
  busy.value = 'sync';
  applying.value = actions.size > 1 ? 'mixed' : [...actions][0] ?? null;
  try {
    // Copies alone go to the endpoint that can only copy. Otherwise each resource names the status it was chosen with,
    // so the backend refuses one that a newer report gives another status, and another action.
    const result = applying.value === 'sync'
      ? await api<SyncResult>('rss-sync/copy', 'POST', { ids: rows.map(row => row.id), gdaFiles })
      : await api<SyncResult>('rss-sync/apply', 'POST', {
        resources: rows.map(row => ({ id: row.id, category: row.category, ...(gdaFiles[row.id] ? { gdaFile: gdaFiles[row.id] } : {}) })),
      });
    applyLibrary(result.library);
    // An image sequence is one resource, however many of its files were copied or deleted.
    const synced = result.resources ?? result.copied.length;
    const done = [
      synced ? `${synced} resource${plural(synced)} synced` : '',
      result.removed ? `${result.removed} invalid resource${plural(result.removed)} removed from the descriptors` : '',
      result.deleted ? `${result.deleted} supplementary resource${plural(result.deleted)} deleted` : '',
    ].filter(Boolean).join(', ');
    const [failure] = result.failures;
    if (failure) notify(`${done || 'Nothing changed'}; ${result.failures.length} failed. ${failure.name}: ${failure.message}`, true);
    else notify(`${done ? `${done[0].toUpperCase()}${done.slice(1)}.` : 'These resources are already in sync.'} Comparing again to update the report.`);
  } catch (e) { notify((e as Error).message, true); } finally { busy.value = ''; applying.value = null; }
}

export async function openFolder(folder: 'source' | 'destination') {
  try {
    await api('open-folder', 'POST', { folder });
    notify(`Opened ${folder === 'source' ? 'GDA' : 'Game'} folder.`);
  } catch (e) { notify((e as Error).message, true); }
}

/** The size, time and image dimensions of files the GDA sync report names, by their absolute paths, and a font's names,
 * glyph count and coverage of each of the given declared character lists. */
export async function resourceDetails(files: string[], chars: string[] = []) {
  return (await api<{ files: Record<string, RssFileDetails> }>('rss-sync/details', 'POST', { files, chars })).files;
}

/** Open the folder a report file is in, or with isFolder, the report folder it names. */
export async function openResourceFolder(file: string, isFolder = false) {
  try {
    await api('rss-sync/open-folder', 'POST', { file, isFolder });
    notify('Opened folder.');
  } catch (e) { notify((e as Error).message, true); }
}

/** Copy an operation's backups back where they were: the given files, or all of them. The files there now are backed
 * up first. Returns what was restored, or null when nothing could be. */
export async function restoreBackup(id: string, files?: string[]) {
  busy.value = 'restore';
  try {
    const result = await api<RestoreResult>('backups/restore', 'POST', { id, ...(files ? { files } : {}) });
    applyLibrary(result.library);
    const parts = [
      result.restored.length ? `Restored ${result.restored.length} file${plural(result.restored.length)}.` : 'Nothing to restore.',
      result.skipped.length ? `${result.skipped.length} already the same as the backup.` : '',
      result.failures.length ? `${result.failures.length} could not be restored: ${result.failures[0].name}: ${result.failures[0].message}` : '',
    ];
    notify(parts.filter(Boolean).join(' '), result.failures.length > 0);
    return result;
  } catch (e) {
    notify((e as Error).message, true);
    return null;
  } finally { busy.value = ''; }
}

/** Delete one GDA sync report of the active workspace, by its file name. Returns the history left, or null when it
 * could not be deleted. */
export async function deleteSyncReport(file: string) {
  busy.value = 'delete-report';
  try {
    const result = await api<RssSyncHistory & { library: LibraryResponse }>('rss-sync/delete-report', 'POST', { file });
    applyLibrary(result.library);
    notify(`Deleted the GDA sync report ${file}.`);
    return result as RssSyncHistory;
  } catch (e) {
    notify((e as Error).message, true);
    return null;
  } finally { busy.value = ''; }
}

/** Write the new positions of a view's elements, by index, into its file, from the layout of the given revision; the
 * view's renders are asked for again. Returns its new layout, or null when it could not be saved. */
export async function saveViewPositions(file: string, name: string, revision: string, positions: { index: number; x: number; y: number }[]) {
  try {
    const result = await api<{ layout: ViewLayout; library: LibraryResponse }>('rss-sync/view-positions', 'POST', { file, revision, positions });
    applyLibrary(result.library);
    viewSaves[file] = (viewSaves[file] ?? 0) + 1;
    notify(`Saved the position${plural(positions.length)} of ${positions.length} element${plural(positions.length)} in ${name}.`);
    return result.layout;
  } catch (e) {
    notify((e as Error).message, true);
    return null;
  }
}

/** How an asset of the asset report that no descriptor declares can be declared. */
export function declarationOptions(asset: string) {
  return getJSON<DeclarationOptions>(`/api/asset-report/declaration?asset=${encodeURIComponent(asset)}`);
}

/** Add an entry that declares an asset of the asset report to a descriptor of the game, which then gets a new asset
 * report; the asset's details follow it. Returns whether it was declared. */
export async function declareAsset(body: { asset: string; kind: DeclarationKind; descriptor: string } & Record<string, unknown>) {
  busy.value = 'declare';
  try {
    const result = await api<{ library: LibraryResponse; asset: string | null; descriptor: string; line: number }>('asset-report/declaration', 'POST', body);
    applyLibrary(result.library);
    if (result.asset) ui.inspecting = result.asset;
    notify(`Declared ${typeof body.id === 'string' ? body.id : 'the asset'} in ${result.descriptor}:${result.line}.`);
    return true;
  } catch (e) {
    notify((e as Error).message, true);
    return false;
  } finally { busy.value = ''; }
}

/** How an image sequence of the asset report can be made into a movie. */
export function movieOptions(asset: string) {
  return getJSON<MovieOptions>(`/api/asset-report/movie?asset=${encodeURIComponent(asset)}`);
}

/** How a movie's file can be recreated, from a source or, without one, from the likeliest. */
export function recreateMovieOptions(asset: string, source?: string) {
  const query = source === undefined ? '' : `&source=${encodeURIComponent(source)}`;
  return getJSON<RecreateMovieOptions>(`/api/asset-report/movie-file?asset=${encodeURIComponent(asset)}${query}`);
}

/** Encode a movie again: into its own file, keeping its path and RSS keys, or into a new file at path, whose details
 * then open, the RSS keys moving to it unless moveKeys is false. */
export async function recreateMovie(body: {
  asset: string; source: string; movieFormat: MovieFormat; encoder: MovieEncoder; fps: number; quality: number; gopSize: number;
  width?: number; height?: number; path?: string; moveKeys?: boolean;
}, path: string) {
  busy.value = 'movie';
  try {
    const result = await api<{ library: LibraryResponse; asset: string | null }>('asset-report/movie-file', 'POST', body);
    applyLibrary(result.library);
    if (body.path === undefined) {
      notify(`Recreated ${path}.`);
    } else {
      if (result.asset) ui.inspecting = result.asset;
      notify(`Made ${body.path}.${body.moveKeys === false ? ` ${path} keeps its RSS keys.` : ''}`);
    }
    return true;
  } catch (e) {
    notify((e as Error).message, true);
    return false;
  } finally { busy.value = ''; }
}

/** Encode an image sequence as a movie file of the game and declare it under a new RSS key, then show the movie. A movie
 * plays once unless its Anim element sets loopCount, so the message says when the sequence loops otherwise. */
export async function createMovie(body: {
  asset: string; id: string; path: string; descriptor: string; movieFormat: MovieFormat; encoder: MovieEncoder; fps?: number;
  quality: number; gopSize: number;
  width?: number; height?: number;
  overwrite?: boolean; declare?: boolean;
}, sequence: { id: string | null; loopCount: number }) {
  busy.value = 'movie';
  try {
    const result = await api<{ library: LibraryResponse; asset: string | null; descriptor: string | null; line: number | null; entries: unknown[]; updated: number }>('asset-report/movie', 'POST', body);
    applyLibrary(result.library);
    if (result.asset) ui.inspecting = result.asset;
    const updated = result.updated ? ` ${result.updated} entr${result.updated === 1 ? 'y' : 'ies'} already naming it now declare${result.updated === 1 ? 's' : ''} its format, ${body.movieFormat}.` : '';
    if (!result.descriptor) {
      notify(`Made ${body.path}.${updated || ' It has no RSS key, so no view can name it until it is declared.'}`);
      return true;
    }
    const loop = sequence.loopCount === 1 ? '' : ` Set the element's loopCount to ${sequence.loopCount}: a movie plays once unless it does.`;
    const times = result.entries.length > 1 ? ` ${result.entries.length} times, for the sequence's resolutions and languages,` : '';
    notify(`Made ${body.path} and declared it as ${body.id}${times} in ${result.descriptor}:${result.line}. Name ${body.id} in an Anim element's rssKey instead of ${sequence.id ?? 'the sequence'}.${loop}${updated}`);
    return true;
  } catch (e) {
    notify((e as Error).message, true);
    return false;
  } finally { busy.value = ''; }
}

/** A text file of the game's resources, as the asset details edit it: its text, and the revision that saving it gives back. */
export function readTextFile(file: string) {
  return getJSON<{ text: string; revision: string }>(`/api/asset-report/text?file=${encodeURIComponent(file)}`);
}

/** Save the text of a text file, whose previous version is saved in the backups, and generate the asset report again.
 * Returns the file's new revision, or null when it was not saved. */
export async function saveTextFile(file: string, text: string, revision: string) {
  try {
    const result = await api<{ revision: string; library: LibraryResponse }>('asset-report/text', 'POST', { file, text, revision });
    applyLibrary(result.library);
    notify(`Saved ${splitPath(file).name}.`);
    return result.revision;
  } catch (e) {
    notify((e as Error).message, true);
    return null;
  }
}

/** The views that use the RssKeys of an asset of the asset report. */
export async function assetUses(asset: string) {
  return (await getJSON<{ views: AssetUse[] }>(`/api/asset-report/uses?asset=${encodeURIComponent(asset)}`)).views;
}

/** Remove an asset of the asset report from the game: the entries that declare it and its files in the game folder,
 * which are saved in the backups first, and the folders that this leaves empty; one whose RssKeys views use only with
 * confirmUsed. The asset report is generated again. Returns whether it was removed. */
export async function removeAsset(asset: string, confirmUsed = false) {
  busy.value = 'remove';
  try {
    const result = await api<{ library: LibraryResponse; name: string; entries: number; files: number; folders: string[]; kept: string[]; shared: string[] }>(
      'asset-report/remove', 'POST', { asset, confirmUsed });
    applyLibrary(result.library);
    if (ui.inspecting === asset) ui.inspecting = null;
    const parts = [result.entries ? `${result.entries} entr${result.entries === 1 ? 'y' : 'ies'}` : '', result.files ? `${result.files} file${plural(result.files)}` : '',
      result.folders.length ? `${result.folders.length} empty folder${plural(result.folders.length)}` : ''].filter(Boolean);
    const kept = [result.kept.length ? ` ${result.kept.length} file${plural(result.kept.length)} kept, still declared.` : '',
      result.shared.length ? ` ${result.shared.length} shared file${plural(result.shared.length)} kept.` : ''].join('');
    const removed = parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}` : parts[0];
    notify(`Removed ${result.name}${removed ? `: ${removed}` : ''}.${kept}`);
    return true;
  } catch (e) {
    notify((e as Error).message, true);
    return false;
  } finally { busy.value = ''; }
}

export async function openResourceFile(file: string) {
  try {
    await api('rss-sync/open-file', 'POST', { file });
    notify('Opened file in VS Code.');
  } catch (e) { notify((e as Error).message, true); }
}

async function declarationPath(descriptor: string) {
  return (await api<{ file: string }>(`rss-sync/declaration-path?descriptor=${encodeURIComponent(descriptor)}`, 'GET')).file;
}

export async function copyDeclarationPath(descriptor: string) {
  try {
    await copy(await declarationPath(descriptor));
  } catch (e) { notify((e as Error).message, true); }
}

export async function openDeclarationFolder(descriptor: string) {
  try {
    await openResourceFolder(await declarationPath(descriptor));
  } catch (e) { notify((e as Error).message, true); }
}

export async function openDeclaration(descriptor: string, line: number) {
  try {
    await api('rss-sync/open-declaration', 'POST', { descriptor, line });
    notify('Opened declaration in VS Code.');
  } catch (e) { notify((e as Error).message, true); }
}

/** Opens a line of the browser game's sources (a file by its path in frontend/src/game) in VS Code. */
export async function openGameSource(file: string, line: number) {
  try {
    await api('game/open-source', 'POST', { file, line });
    notify(`Opened ${file}:${line} in VS Code.`);
  } catch (e) { notify((e as Error).message, true); }
}

/** Opens an export of the browser game, by its id: its folder, or a file of it in VS Code. */
export async function openGameExport(id: string, file?: string) {
  try {
    await api('game/open-export', 'POST', { id, file });
    notify(file ? `Opened ${file} in VS Code.` : 'Opened folder.');
  } catch (e) { notify((e as Error).message, true); }
}

export async function openViewElement(file: string, index: number) {
  try {
    await api('rss-sync/open-view-element', 'POST', { file, index });
    notify('Opened view element in VS Code.');
  } catch (e) { notify((e as Error).message, true); }
}

export async function copy(text: string, message = 'Path copied to clipboard.') {
  try {
    await navigator.clipboard.writeText(text);
    notify(message);
  } catch { notify('Clipboard access is unavailable in this browser.', true); }
}


export async function saveSettings(settings: Pick<WorkspaceConfig, 'name' | 'source' | 'destination'>) {
  busy.value = 'settings';
  try {
    const library = await api<LibraryResponse>('settings', 'PUT', settings);
    applyLibrary(library);
    navigate('library');
    notify(library.missingFolders.length ? 'Workspace saved, but a folder does not exist. Check Workspace settings.' : 'Workspace connected successfully.');
    return true;
  } catch (e) {
    notify((e as Error).message, true);
    return false;
  } finally { busy.value = ''; }
}

export function appSettings() { return getJSON<AppSettings>('/api/app-settings'); }

/** Saves the working folder, where the app keeps its data from its next start. */
export async function saveAppSettings(workingPath: string) {
  busy.value = 'settings';
  try {
    const settings = await api<AppSettings>('app-settings', 'PUT', { workingPath });
    notify(settings.restartNeeded ? 'Global settings saved. Restart EGT GDA Sync to use the new working folder.' : 'Global settings saved.');
    return settings;
  } catch (e) {
    notify((e as Error).message, true);
    return null;
  } finally { busy.value = ''; }
}

export async function selectWorkspace(id: string) {
  if (busy.value || id === config.value.defaultWorkspace || !canNavigate()) return;
  busy.value = 'settings';
  try {
    const library = await api<LibraryResponse>('workspace', 'PUT', { id });
    ui.inspecting = null;
    ui.resourceActions = null;
    applyLibrary(library);
    applyNavigation('dashboard');
    notify(`Switched to ${library.config.name}.`);
  } catch (e) { notify((e as Error).message, true); } finally { busy.value = ''; }
}

export async function stopApplication() {
  ui.shutdownConfirm = false;
  busy.value = 'shutdown';
  try {
    await api('shutdown');
    stopped.value = true;
  } catch (e) { notify((e as Error).message, true); } finally { busy.value = ''; }
}

export function moveFolders(path: string) { return getJSON<MoveFolderList>(`/api/asset-report/move/folders?path=${encodeURIComponent(path)}`); }
export function browseMoveFolder() { return api<{ path: string | null }>('asset-report/move/browse'); }
export function movePreview(body: MoveRequest) { return api<ChangePlan>('asset-report/move/preview', 'POST', body); }
export function renameKeyPreview(body: RenameKeyRequest) { return api<ChangePlan>('asset-report/rename-key/preview', 'POST', body); }
export async function moveAssets(body: MoveRequest, fingerprint: string) {
  busy.value = 'move';
  try {
    const result = await api<{ library: LibraryResponse; assets: Record<string, string> }>('asset-report/move', 'POST', { ...body, fingerprint });
    const inspecting = ui.inspecting;
    applyLibrary(result.library);
    if (inspecting && result.assets[inspecting]) ui.inspecting = result.assets[inspecting];
    notify('Moved assets. The operation can be restored from Backups.');
  } finally { busy.value = ''; }
}
export async function renameKey(body: RenameKeyRequest, fingerprint: string) {
  busy.value = 'rename';
  try {
    const result = await api<{ library: LibraryResponse }>('asset-report/rename-key', 'POST', { ...body, fingerprint });
    applyLibrary(result.library);
    notify('Renamed the RssKey. The operation can be restored from Backups.');
  } finally { busy.value = ''; }
}
