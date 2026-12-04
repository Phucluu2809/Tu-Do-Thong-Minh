import { icon } from './icons.js';
import * as auth from './auth.js?v=security-i1-i10';

const config = window.LOCKER_CONFIG;
const servoConfig = config.servo;
const autoConfig = config.autoClose;
const cameraConfig = config.camera || {source:'raspberry-pi',index:0};
const testMode = config.mode !== 'production';
const faceEnabled = config.mode !== 'demo';
const stationButtonTimeout = config.stationButtons?.timeoutSeconds || 30;
const modeLabel = config.mode === 'hardware' ? 'TEST GPIO THẬT · dữ liệu ' + (config.storage === 'sqlite' ? 'SQLite' : 'RAM') : config.mode === 'demo' ? 'Mô phỏng · không dùng GPIO' : config.storage === 'sqlite' ? 'Raspberry Pi 4 · SQLite + outbox' : 'Raspberry Pi 4 · Firebase';
let diagnosticData = null, diagnosticPolling = false;
let adminLiveData = null, adminLivePolling = false, adminStateSync = false, adminStateSyncAt = 0;
const $ = (selector, root = document) => root.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const statusNames = { waiting: 'Chờ giao', deposit: 'Đang gửi', stored: 'Đã gửi tủ', pickup: 'Đang lấy', done: 'Đã nhận', needs_review: 'Cần xử lý đơn', cancelled: 'Đã hủy' };
const statusColors = { waiting: 'amber', deposit: 'blue', stored: 'green', pickup: 'blue', done: 'gray', needs_review: 'amber', cancelled: 'gray' };
const titles = { station: 'Trạm giao nhận', overview: 'Tổng quan', lockers: 'Quản lý ngăn tủ', orders: 'Đơn hàng', account: 'Quản lý tài khoản', activity: 'Nhật ký hoạt động', help: 'Hướng dẫn sử dụng', system: 'Thông tin hệ thống' };
let user = null, data = { orders: [], slots: [], events: [] }, page = 'station', phase = 'deposit';
let stream = null, cameraMessage = '', loadingState = false, actionBusy = false;
let cameraPollTimer = null, cameraImage = '', lastCameraCode = '', clientBarcodeDetector = null;
let cameraPending = false;
let faceDeviceStream = null, faceCameraStarting = false;
let stationModeTimer = null;
let stationModeExpired = false;
let stationModeTimeoutSeconds = stationButtonTimeout;
let stationInputPolling = false;
let buttonWorkflowBusy = false, pendingStationButton = null;
let scanPreviewTimer = null, scanPreviewSequence = null;
let query = '', filter = 'all', orderPage = 1, pollTimer, connected = false, active = null;
let authEpoch = 0;
let adminOrderDraft = null;
let adminRecoverDraft = null;
let operationTimer = null, operationPolling = false, operationUncertain = false, lastOperationError = '';
try { active = JSON.parse(sessionStorage.getItem('lockerhub-operation') || 'null'); } catch { sessionStorage.removeItem('lockerhub-operation'); }
const modal = $('#modal');
const modalContent = $('.modal-content', modal);
const toasts = $('#toasts');
modal.addEventListener('close', () => {
  stopFaceDeviceCamera();
  if (!modal.open) $('#account-portrait', modal)?.removeAttribute('src');
  if (!modal.open && toasts.parentElement === modal) document.body.append(toasts);
});

async function api(path, body, method, timeoutMs) {
  const headers = {};
  const token = await auth.token();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs ?? ((path.startsWith('station/') || path.startsWith('face/')) ? 60000 : 20000));
  let response;
  try {
    response = await fetch(`/api/${path}`, { method: method || (body === undefined ? 'GET' : 'POST'), headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store', signal: controller.signal });
  } catch (error) {
    const requestError = new Error(error.name === 'AbortError' ? 'Gateway phản hồi quá lâu. Chưa xác định được kết quả; hãy kiểm tra trạng thái hoặc liên hệ quản lý.' : 'Mất kết nối gateway. Kiểm tra mạng rồi thử lại; giữ nguyên tab nếu đang giao nhận.');
    requestError.uncertain = error.name === 'AbortError' || ['station/complete','station/reopen'].includes(path);
    throw requestError;
  } finally { clearTimeout(timeout); }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && user && path !== 'station/pickup-account') {
      await signOut(false);
      toast('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.', true);
    }
    const error = new Error(typeof result.detail === 'string' ? result.detail : 'Không thể xử lý yêu cầu. Vui lòng kiểm tra dữ liệu và thử lại.');
    error.status = response.status;
    throw error;
  }
  return result;
}

function toast(text, error = false) {
  const node = document.createElement('div');
  node.className = `toast${error ? ' error' : ''}`;
  node.textContent = text;
  const host = modal.open ? modal : document.body;
  if (toasts.parentElement !== host) host.append(toasts);
  toasts.append(node);
  setTimeout(() => node.remove(), 5500);
}

function setConnected(value) {
  connected = value;
  $('#connection-dot').classList.toggle('offline', !value);
  $('#connection-label').textContent = value ? 'Gateway đã kết nối' : 'Mất kết nối gateway';
  $('#mode-label').textContent = modeLabel;
}

function date(value, timeOnly = false) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.valueOf()) ? '—' : new Intl.DateTimeFormat('vi-VN', timeOnly ? { hour: '2-digit', minute: '2-digit' } : { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }).format(d);
}

const badge = (text, color) => `<span class="badge ${color}">${esc(text)}</span>`;
function banner() {
  if (config.mode === 'hardware') return `<div class="demo-banner hardware-banner">${icon('info')}<span><strong>GPIO THẬT</strong> · Servo và cảm biến đang hoạt động.</span></div>`;
  return config.mode === 'demo' ? `<div class="demo-banner">${icon('info')}<span><strong>DEMO</strong> · Servo và cảm biến đang được mô phỏng.</span><button class="text-button" data-action="${user ? 'help' : 'login'}">${user ? 'Hướng dẫn' : 'Đăng nhập thử'}</button></div>` : '';
}

function heading(title, description, actions = '', eyebrow = '') {
  return `<div class="page-heading"><div>${eyebrow ? `<div class="eyebrow">${esc(eyebrow)}</div>` : ''}<h1>${esc(title)}</h1><p>${description}</p></div>${actions ? `<div class="heading-actions">${actions}</div>` : ''}</div>`;
}

function updateShell() {
  const role = user?.role;
  const avatar = ({admin: 'QL', resident: 'CD', viewer: 'GS'})[role] || 'LH';
  const roleLabel = ({admin: 'Quản trị viên', resident: `Căn hộ ${esc(user?.apt)}`, viewer: 'Tài khoản chỉ xem'})[role];
  const links = user?.role === 'admin' ? [['overview','grid'],['lockers','locker'],['orders','package'],['activity','activity']] : user ? [['overview','grid'],['orders','package']] : [['station','scan']];
  if (role === 'admin') links.push(['station','scan']);
  if (role === 'resident') links.push(['account','user']);
  if (user?.role === 'viewer') links.splice(1);
  $('#navigation').innerHTML = links.map(([key, symbol]) => `<a href="#${key}" class="nav-link ${page === key ? 'active' : ''}" ${page === key ? 'aria-current="page"' : ''}>${icon(symbol)}${user?.role === 'resident' && key === 'orders' ? 'Đơn hàng của tôi' : titles[key]}</a>`).join('') + `<div class="nav-separator"></div><a href="#help" class="nav-link ${page === 'help' ? 'active' : ''}" ${page === 'help' ? 'aria-current="page"' : ''}>${icon('help')}Hướng dẫn sử dụng</a>${user?.role === 'admin' ? `<a href="#system" class="nav-link ${page === 'system' ? 'active' : ''}" ${page === 'system' ? 'aria-current="page"' : ''}>${icon('settings')}Thông tin hệ thống</a>` : ''}`;
  $('#profile').innerHTML = user ? `<div class="profile"><span class="avatar">${avatar}</span><div><strong>${esc(user.name || user.email)}</strong><small>${roleLabel}</small></div><button class="icon-button" data-action="logout" aria-label="Đăng xuất" title="Đăng xuất">${icon('logout')}</button></div>` : `<button class="btn btn-full btn-soft" data-action="login">${icon('login')} Đăng nhập tài khoản</button>`;
  $('#top-avatar').textContent = avatar;
  $('#top-avatar').title = user?.email || 'LockerHub';
  $('#top-logout').hidden = !user;
  $('#top-logout').innerHTML = user ? icon('logout') : '';
  document.title = `${titles[page]} · LockerHub`;
}

function actions() {
  const devReset = user?.role === 'admin' && config.devResetEnabled ? '<button class="btn danger-text" data-action="dev-reset">Reset DEV</button>' : '';
  return devReset + `${user?.role === 'admin' && config.mode === 'production' ? `<button class="btn btn-soft" data-action="admin-account-new">${icon('user')}Tạo tài khoản</button>` : ''}${user?.role === 'admin' ? `<button class="btn btn-primary" data-action="admin-order-new">${icon('plus')}Tạo đơn hàng</button>` : ''}${user?.role === 'resident' ? `<button class="btn btn-primary" data-action="register">${icon('plus')}Đăng ký đơn hàng</button>` : ''}<button class="btn" data-action="refresh">${icon('refresh')}Làm mới</button>${user ? `<button class="btn mobile-logout" data-action="logout" title="Đăng xuất">${icon('logout')}<span>Đăng xuất</span></button>` : ''}`;
}

function render() {
  updateShell();
  if (page !== 'station') stopCamera();
  const renderers = { station: renderStation, overview: user?.role === 'admin' ? renderAdmin : user?.role === 'viewer' ? renderViewer : renderResident, lockers: renderLockers, orders: renderOrdersPage, account: renderAccount, activity: renderActivity, help: renderHelp, system: renderSystem };
  const main = $('#main');
  main.dataset.page = page;
  main.dataset.role = user?.role || 'guest';
  main.innerHTML = (renderers[page] || renderStation)();
  if (page === 'account') void refreshAccountFace();
  if (page === 'system') void pollOtaStatus();
  if (page === 'station' && stream) attachCamera();
  setCameraPending(cameraPending);
  if (page === 'station') { paintDiagnostics(); pollDiagnostics(); }
  if (user?.role === 'admin' && ['overview','lockers'].includes(page)) {
    paintAdminLive();
    pollAdminLive();
  }
}

function metrics(resident = false) {
  const orders = data.orders;
  const occupied = data.slots.filter(s => s.code).length;
  const free = data.slots.filter(s => !s.code && !s.phase && s.occupancy === 'empty').length;
  const blocked = data.slots.filter(s => s.phase || s.occupancy === 'unknown' || (s.code ? s.occupancy !== 'occupied' : s.occupancy !== 'empty')).length;
  const items = resident ? [
    ['Đơn hàng của tôi', orders.length, 'package', 'Đã đăng ký tại tòa nhà', ''],
    ['Đang chờ giao', orders.filter(o => o.status === 'waiting').length, 'truck', 'Đang chờ người giao', ''],
    ['Đang ở trong tủ', orders.filter(o => o.status === 'stored').length, 'locker', 'Ghé sảnh để nhận kiện', ''],
    ['Đã nhận thành công', orders.filter(o => o.status === 'done').length, 'checkCircle', 'Đã lấy khỏi tủ', ''],
  ] : [
    ['Ngăn đang sử dụng', occupied, 'locker', `${occupied}/4 ngăn đã lưu kiện`, '/ 4'],
    ['Ngăn trống sẵn sàng', free, 'grid', free ? 'Có thể tiếp nhận kiện mới' : 'Chưa có ngăn đạt điều kiện', 'ngăn'],
    ['Đơn đang chờ giao', orders.filter(o => o.status === 'waiting').length, 'package', 'Đã được cư dân đăng ký', 'đơn'],
    ['Cần theo dõi', blocked, 'activity', blocked ? 'Có lượt giao nhận hoặc số đo lệch' : 'Dữ liệu ngăn và cảm biến khớp', 'ngăn'],
  ];
  return `<div class="metrics">${items.map(([label, value, symbol, note, suffix], i) => `<div class="metric"><div class="metric-top"><span>${label}</span><span class="metric-icon">${icon(symbol)}</span></div><div class="metric-number">${value}<small>${suffix}</small></div><div class="metric-bottom"><span class="tiny-dot"></span>${note}</div>${!resident && i === 0 ? `<progress class="occupancy-progress" max="4" value="${value}" aria-label="Số ngăn có kiện"></progress>` : ''}</div>`).join('')}</div>`;
}

function emptySlotNote(slot) {
  if (slot.occupancy === 'empty') return 'Trống theo cảm biến';
  if (slot.distance == null) return 'Không có số đo hợp lệ; kiểm tra cảm biến';
  if (config.parcelPresenceThresholdCm != null) {
    return `Đo ${slot.distance} cm · có kiện khi dưới ${config.parcelPresenceThresholdCm} cm`;
  }
  const [low, high] = config.emptyDistanceRangeCm || [10, 13];
  return `Đo ${slot.distance} cm · ngăn trống cần ${low}–${high} cm`;
}

function adminSlotView(slot, live = null) {
  if (live?.maintenanceOpen) return {label:'Đang bảo trì', color:'amber', state:'busy'};
  const phase = live ? live.phase : slot.phase;
  const hasCode = live ? Boolean(live.code) : Boolean(slot.code);
  if (phase) return {label:phase === 'deposit' ? 'Đang gửi' : 'Đang lấy', color:'amber', state:'busy'};
  if (live && adminLiveData?.stale) return {label:'Chờ cảm biến', color:'gray', state:''};
  const occupancy = live?.occupancy ?? slot.occupancy;
  if (occupancy !== 'empty' && occupancy !== 'occupied') return {label:'Cần kiểm tra', color:'amber', state:'fault'};
  if (occupancy === 'occupied' && !hasCode) return {label:'Có kiện · chưa gắn đơn', color:'amber', state:'fault'};
  if (occupancy === 'empty' && hasCode) return {label:'Trống · còn đơn liên kết', color:'amber', state:'fault'};
  if (live?.doorCommand === 'open_commanded') return {label:'Đã gửi lệnh mở', color:'amber', state:'busy'};
  return hasCode
    ? {label:live?.doorCommand === 'closed_commanded' ? 'Đã giao hàng' : 'Có kiện hàng', color:'green', state:'occupied'}
    : {label:'Sẵn sàng', color:'gray', state:''};
}

function slotCards(full = false) {
  if (!data.slots.length) return '<div class="empty-state">Chưa có dữ liệu ngăn tủ.</div>';
  return `<div class="slot-grid">${data.slots.map(s => {
    const live = adminLiveData?.slots?.find(item => item.slot === s.id + 1);
    const view = adminSlotView(s, live);
    const order = data.orders.find(o => o.code === (s.pending || s.code));
    const door = s.doorObservation ? ({UNKNOWN:'Chưa xác minh cửa',OPENING:'Đang gửi lệnh mở',OPEN_COMMAND_ACK:'Đã gửi lệnh mở',CLOSING:'Đang gửi lệnh đóng',CLOSED_UNVERIFIED:'Đã gửi lệnh đóng · chưa xác minh khóa',FAULT:'Lệnh cơ khí lỗi'})[s.doorObservation] : '';
    const liveDistance = live?.distance ?? s.distance;
    const liveAngle = live?.angle ?? s.angle;
    const command = ({unknown:'Chưa có lệnh điều khiển',open_commanded:'Đã gửi lệnh mở',closed_commanded:'Đã gửi lệnh đóng',intermediate_commanded:'Đã gửi góc trung gian'})[live?.doorCommand] || 'Đang chờ trạng thái controller';
    const manualConfigured = config.runtimeConfig?.adminManualControl !== false;
    const disabled = !manualConfigured || adminLiveData?.busy || adminLiveData?.adminManualAllowed === false || actionBusy;
    const manual = user?.role === 'admin' ? `<div class="admin-manual-actions"><div class="admin-door-state" data-admin-door="${s.id + 1}">${esc(command)}</div><div><button class="btn btn-soft" data-admin-servo="open" data-slot="${s.id + 1}" ${disabled ? 'disabled' : ''}>Mở ${esc(servoConfig.openAngle)}°</button><button class="btn" data-admin-servo="close" data-slot="${s.id + 1}" ${disabled ? 'disabled' : ''}>Đóng ${esc(servoConfig.closedAngle)}°</button></div></div>` : '';
    const emptyDetail = full ? `<div class="slot-meta">${esc(emptySlotNote(s))}</div>` : '';
    const recovery = full && user?.role === 'admin' ? `<button class="btn btn-soft admin-recover-button" data-action="admin-recover-empty" data-slot="${s.id + 1}">Đóng và giải phóng ngăn</button>` : '';
    return `<article class="slot-card ${user?.role === 'admin' ? 'admin-controlled' : ''} ${view.state}" data-admin-slot-card="${s.id + 1}"><div class="slot-header"><span class="slot-title">${icon('locker')}Ngăn ${String(s.id + 1).padStart(2,'0')}</span><span data-admin-slot-badge="${s.id + 1}">${badge(view.label, view.color)}</span></div><div class="slot-body">${s.pending || s.code ? `<div class="parcel-code">${esc(s.pending || s.code)}</div><div class="slot-meta">Căn hộ ${esc(order?.apt || '—')}</div>` : `<div class="slot-empty">${icon('package')}Chưa có kiện hàng</div>${emptyDetail}`}${full && door ? `<div class="slot-meta">${esc(door)}</div>` : ''}${manual}${recovery}</div><div class="slot-footer"><span data-admin-distance="${s.id + 1}">${icon('sensor')}${liveDistance == null ? 'Không có số đo' : `${esc(liveDistance)} cm`}</span><span data-admin-angle="${s.id + 1}">${icon('info')}${liveAngle == null ? 'Chưa có góc lệnh' : `${esc(liveAngle)}°`}</span></div></article>`;
  }).join('')}</div>`;
}

function lockerPanel(full = false) {
  return `<section class="panel"><div class="panel-header"><div><h2>Trạng thái 4 ngăn</h2><p id="admin-live-status">Đang tải tín hiệu cảm biến…</p></div>${badge(config.locker, 'green')}</div><div class="panel-body"><div class="legend"><span><i class="occupied"></i>Có kiện</span><span><i></i>Trống</span><span><i class="busy"></i>Cần kiểm tra</span></div>${slotCards(full)}<p class="panel-note">${icon('info')}Góc hiển thị là lệnh cuối. Hãy quan sát cửa thực tế trước khi thao tác.</p>${full ? `<hr class="divider"><div class="account-row"><span>Góc đóng</span><strong>${esc(servoConfig.closedAngle)}°</strong></div><div class="account-row"><span>Góc mở</span><strong>${esc(servoConfig.openAngle)}°</strong></div>` : ''}</div></section>`;
}

function eventsMarkup(limit = 5) {
  return data.events.length ? data.events.slice(0, limit).map(event => `<div class="event"><span class="event-icon">${icon(event.text.includes('Hoàn tất') || event.text.includes('Đã gửi') ? 'check' : event.text.includes('ĐỐI SOÁT') ? 'shield' : 'package')}</span><div class="event-content"><strong>${esc(event.text)}</strong><small>${date(event.at)}</small></div></div>`).join('') : `<div class="empty-state">${icon('activity')}Chưa có hoạt động được ghi nhận.</div>`;
}

function strip() {
  return `<div class="system-strip"><span>${icon('refresh')}Cập nhật ${date(data.updatedAt, true)}</span><span>${config.mode === 'demo' ? 'Dữ liệu demo' : 'Dữ liệu hệ thống'}</span></div>`;
}

function renderAdmin() {
  const review = data.orders.filter(o => o.status === 'needs_review').length;
  return heading('Tổng quan hệ thống', 'Theo dõi tủ và đơn hàng hôm nay.', actions()) + banner() + (!connected ? '<div class="connection-warning">Mất kết nối gateway. Đang hiển thị dữ liệu gần nhất.</div>' : '') + (review ? `<div class="connection-warning">${review} đơn cần xử lý.</div>` : '') + metrics() + `<div class="dashboard-grid">${lockerPanel()}<section class="panel"><div class="panel-header"><h2>Hoạt động gần đây</h2>${icon('activity')}</div><div class="timeline timeline-preview">${eventsMarkup(5)}</div><a class="panel-bottom-link" href="#activity">Xem nhật ký</a></section></div>` + orderPanel(true) + strip();
}

function renderViewer() {
  const labels = {empty:'Trống', occupied:'Có kiện', unknown:'Chưa xác định'};
  return heading('Trạng thái ngăn', 'Tài khoản chỉ xem.', actions()) +
    `<div class="slot-grid">${data.slots.map(slot => `<article class="slot-card"><div class="slot-header">Ngăn ${slot.id + 1}</div><div class="slot-body">${esc(labels[slot.occupancy] || labels.unknown)}</div></article>`).join('')}</div>`;
}

function renderResident() {
  const ready = data.orders.filter(o => o.status === 'stored').length;
  const waiting = data.orders.filter(o => o.status === 'waiting').length;
  const welcomeTitle = ready ? `${ready} kiện đang chờ bạn tại tủ` : waiting ? `${waiting} đơn đang chờ giao` : 'Chưa có kiện chờ nhận';
  const pickupGuide = faceEnabled
    ? 'Tại trạm, chọn Nhận hàng rồi bấm Quét mặt. Tủ sẽ mở các ngăn có hàng của bạn.'
    : 'Trong demo, chọn Nhận hàng tại trạm và nhập mã vận đơn.';
  const welcomeText = ready ? pickupGuide : waiting
    ? 'Bạn có thể xem trạng thái của từng đơn bên dưới.'
    : 'Sắp có hàng? Đăng ký mã vận đơn để người giao có thể gửi vào tủ.';
  const pickupAction = ready ? `<div class="pickup-actions">
    <button class="btn btn-primary resident-pickup-button" data-action="resident-pickup">${icon('scan')}Nhận hàng</button>
    <button class="btn" data-action="issue-pickup-otp">Tạo mã nhận hàng</button>
  </div>` : '';
  return heading(`Xin chào, ${user.name || 'cư dân'}!`, `Căn hộ <strong>${esc(user.apt)}</strong>`, actions()) + banner() + `<div class="welcome-card"><div><h2>${welcomeTitle}</h2><p>${welcomeText}</p>${pickupAction}</div>${icon('package')}</div>` + metrics(true) + orderPanel(false) + strip();
}

function renderAccount() {
  const details = [['Họ và tên', user.name], ['Email đăng nhập', user.email], ['Căn hộ', user.apt],
    ['Cụm tủ', user.locker || config.locker]];
  return heading('Quản lý tài khoản', 'Thông tin cá nhân và khuôn mặt dùng để nhận hàng.') +
    `<div class="system-details"><section class="panel"><h2>Thông tin cá nhân</h2>
      ${details.map(([label, value]) => `<div class="account-row"><span>${label}</span><strong>${esc(value || '—')}</strong></div>`).join('')}
    </section><section class="panel"><h2>Khuôn mặt nhận hàng</h2>
      <p id="account-face-status" role="status">${faceEnabled ? 'Đang kiểm tra mẫu khuôn mặt…' : 'Đăng ký khuôn mặt chỉ có trên tủ thật hoặc chế độ kiểm thử phần cứng.'}</p>
      <button class="btn btn-soft" data-action="face-profile" ${faceEnabled ? '' : 'disabled'}>${icon('face')}Quản lý khuôn mặt</button>
    </section></div>`;
}

async function refreshAccountFace() {
  const status = $('#account-face-status');
  if (!status || !faceEnabled || user?.role !== 'resident') return;
  try {
    const {enrolled} = await api('face');
    if (status.isConnected) status.textContent = enrolled ? 'Đã đăng ký khuôn mặt' : 'Chưa đăng ký khuôn mặt';
  } catch (error) {
    if (status.isConnected) status.textContent = `Không đọc được trạng thái. ${error.message}`;
  }
}

function portraitControls() {
  return `<section class="face-portrait-section"><h3>Ảnh chân dung</h3>
    <div class="face-portrait-layout">
      <div class="account-portrait"><span id="account-portrait-placeholder" aria-hidden="true">${icon('user')}</span>
        <img id="account-portrait" alt="Ảnh chân dung của tôi" hidden></div>
      <div>
        <p id="account-portrait-status" role="status">Đang tải ảnh chân dung…</p>
        <div class="form-field"><label for="account-portrait-file">Chọn ảnh JPG hoặc PNG, tối đa 2 MB</label>
          <input id="account-portrait-file" type="file" accept="image/jpeg,image/png"></div>
        <div class="heading-actions"><button type="button" class="btn btn-primary" data-action="portrait-save">Lưu ảnh</button>
          <button type="button" class="btn" data-action="portrait-delete" hidden>Xóa ảnh</button></div>
      </div>
    </div>
  </section>`;
}

function portraitError(error) {
  return error.status === 404
    ? 'Gateway chưa hỗ trợ ảnh chân dung. Hãy khởi động lại gateway để nạp bản cập nhật.'
    : error.message;
}

async function refreshAccountPortrait() {
  const picture = $('#account-portrait');
  const status = $('#account-portrait-status');
  const placeholder = $('#account-portrait-placeholder');
  const remove = $('[data-action="portrait-delete"]');
  if (!modal.open || !picture || !faceEnabled || user?.role !== 'resident') return;
  try {
    const {image} = await api('face/portrait');
    if (!modal.open || !picture.isConnected) return;
    if (image) picture.src = 'data:image/jpeg;base64,' + image;
    else picture.removeAttribute('src');
    picture.hidden = !image;
    remove.hidden = !image;
    placeholder.hidden = Boolean(image);
    status.textContent = image ? 'Ảnh này chỉ hiển thị cho tài khoản của bạn.' : 'Bạn chưa thêm ảnh chân dung.';
  } catch (error) {
    if (modal.open && status.isConnected) status.textContent = portraitError(error);
  }
}

function orderPanel(preview = false) {
  const isAdmin = user?.role === 'admin';
  const filters = [['all', 'Tất cả'], ['waiting', 'Chờ giao'], ['stored', 'Trong tủ'], ['done', 'Đã nhận']];
  if (isAdmin) filters.push(['needs_review', 'Cần xử lý']);
  const searchLabel = isAdmin ? 'Tìm mã vận đơn hoặc căn hộ' : 'Tìm mã vận đơn';
  return `<section class="panel orders-panel"><div class="panel-header"><h2>${user?.role === 'admin' ? 'Đơn hàng' : 'Đơn hàng của tôi'}</h2>${preview ? '<a class="text-button" href="#orders">Xem tất cả</a>' : `<button class="text-button" data-action="export">${icon('download')}Xuất CSV</button>`}</div><div class="table-toolbar"><div class="table-tabs" role="group" aria-label="Lọc trạng thái">${filters.map(([key,label]) => `<button class="tab ${filter === key ? 'active' : ''}" data-filter="${key}" aria-pressed="${filter === key}">${label}</button>`).join('')}</div><label class="search-input">${icon('search')}<span class="sr-only">${searchLabel}</span><input type="search" id="order-search" value="${esc(query)}" placeholder="${searchLabel}" autocomplete="off"></label></div><div id="table-region">${tableRows(preview)}</div></section>`;
}

function filteredOrders() {
  return data.orders.filter(o => (filter === 'all' || o.status === filter) && (!query || `${o.code} ${o.apt}`.toLocaleLowerCase('vi').includes(query.toLocaleLowerCase('vi'))));
}

function tableRows(preview = false) {
  const isAdmin = user?.role === 'admin';
  const orders = filteredOrders(), count = preview ? 5 : 10;
  const maxPage = Math.max(1, Math.ceil(orders.length / count));
  orderPage = Math.min(orderPage, maxPage);
  const visible = orders.slice((orderPage - 1) * count, orderPage * count);
  const columns = ['Mã vận đơn', ...(isAdmin ? ['Căn hộ', 'Ngăn tủ'] : []), 'Trạng thái', 'Cập nhật', ...(isAdmin ? ['Thao tác'] : [])];
  const rows = visible.map(order => {
    const slot = isAdmin ? data.slots.find(item => (item.pending || item.code) === order.code) : null;
    return `<tr role="row"><td role="cell" class="code-cell">${icon('package')}<span>${esc(order.code)}</span></td>
      ${isAdmin ? `<td role="cell" data-label="Căn hộ">${esc(order.apt)}</td><td role="cell" data-label="Ngăn tủ">${slot ? 'Ngăn ' + String(slot.id + 1).padStart(2, '0') : '—'}</td>` : ''}
      <td role="cell" data-label="Trạng thái">${badge(statusNames[order.status] || order.status, statusColors[order.status] || 'gray')}</td>
      <td role="cell" data-label="Cập nhật">${date(order.updatedAt)}</td>
      ${isAdmin ? adminOrderButtons(order) : ''}</tr>`;
  }).join('');
  const list = rows
    ? `<div class="table-scroll"><table class="orders-table" role="table" aria-label="Danh sách đơn hàng">
      <thead role="rowgroup"><tr role="row">${columns.map(label => `<th scope="col" role="columnheader">${label}</th>`).join('')}</tr></thead>
      <tbody role="rowgroup">${rows}</tbody></table></div>`
    : `<div class="empty-state">${icon('package')}${query || filter !== 'all' ? 'Không có đơn phù hợp.' : 'Chưa có đơn hàng.'}</div>`;
  return `${list}<div class="table-footer"><span>${orders.length ? `${(orderPage-1)*count+1}–${Math.min(orderPage*count,orders.length)} / ${orders.length} đơn` : '0 đơn hàng'}</span>${!preview && maxPage > 1 ? `<div><button class="tab" data-action="prev-page" ${orderPage <= 1 ? 'disabled' : ''}>Trước</button><span>${orderPage} / ${maxPage}</span><button class="tab" data-action="next-page" ${orderPage >= maxPage ? 'disabled' : ''}>Sau</button></div>` : ''}</div>`;
}

function renderOrdersPage() {
  return heading(user?.role === 'admin' ? 'Đơn hàng' : 'Đơn hàng của tôi', 'Tìm kiếm và cập nhật trạng thái.', actions()) + banner() + orderPanel() + strip();
}
function renderLockers() {
  return heading('Quản lý ngăn tủ', 'Cảm biến, trạng thái và điều khiển từng ngăn.', actions()) + banner() + metrics() + lockerPanel(true) +
    '<section class="panel remote-panel"><div class="panel-header"><h2>Yêu cầu mở ngăn từ xa</h2></div><div class="panel-body" id="remote-open-panel">Đang tải…</div></section>' + strip();
}
function renderActivity() {
  return heading('Nhật ký hoạt động', 'Các sự kiện mới nhất của hệ thống.', actions()) + banner() + `<section class="panel activity-panel"><div class="panel-header"><h2>Hoạt động gần đây</h2>${badge(`${data.events.length} sự kiện`, 'green')}</div><div class="timeline">${eventsMarkup(100)}</div></section>`;
}

function renderStation() {
  const sending = phase === 'deposit';
  const automaticButtons = config.stationButtons?.enabled && config.mode !== 'demo';
  const cameraSending = sending && config.mode === 'production';
  const pickupFace = !sending && faceEnabled;
  const description = sending
    ? 'Dùng mã vận đơn mà cư dân đã đăng ký.'
    : pickupFace ? 'Nhìn thẳng vào camera. Sau khi nhận diện, tủ sẽ mở các ngăn có hàng của bạn.'
      : 'Dùng mã của đơn đã gửi vào tủ để mô phỏng nhận hàng.';
  const submitLabel = sending ? 'Kiểm tra mã và mở ngăn' : 'Nhận hàng thử';
  const codeHint = sending && testMode ? 'Mã thử: VN1001 hoặc GHTK093821.' : sending
    ? 'Mã in trên nhãn kiện hàng.' : 'Dùng một mã của kiện đang ở trong tủ.';
  const headingActions = user
    ? `<button class="btn" data-action="dashboard">${icon('grid')}Trang của tôi</button>`
    : `<button class="btn" data-action="login">${icon('login')}Đăng nhập</button>`;
  const choices = [
    ['deposit', 'truck', 'Gửi hàng', 'Quét hoặc nhập mã vận đơn'],
    ['pickup', 'face', 'Nhận hàng', faceEnabled ? 'Xác thực khuôn mặt' : 'Dùng mã của kiện trong tủ'],
  ];

  return `<section class="station-intro">${heading('Trạm giao nhận', `Sảnh chính · ${esc(config.building)}`, headingActions)}</section>` + banner() + `
    <div class="station-tabs" role="group" aria-label="Bạn muốn làm gì?">
      ${choices.map(([value, symbol, title, detail]) => `
        <button type="button" class="${phase === value ? 'active' : ''}" data-phase="${value}" aria-pressed="${phase === value}" aria-controls="station-workflow">
          <span class="station-choice-icon">${icon(symbol)}</span>
          <span><strong>${title}</strong><small>${detail}</small></span>
        </button>`).join('')}
    </div>
    <section id="station-workflow" class="panel station-form${pickupFace ? ' station-face-workflow' : ''}" aria-label="${sending ? 'Gửi hàng' : 'Nhận hàng'}">
        <h2>${sending ? 'Mã vận đơn của kiện hàng' : pickupFace ? 'Xác thực để nhận hàng' : 'Mã của kiện cần nhận'}</h2>
        <p>${description}</p>
        ${pickupFace ? `<div class="station-face-method">
          <button type="button" class="btn btn-primary btn-full btn-large" data-action="scan-face">${icon('face')}Quét mặt</button>
          ${automaticButtons ? '<p class="field-hint">Bạn cũng có thể nhấn nút quét mặt trên tủ.</p>' : ''}
          ${config.pickupByAccountEnabled ? `<details class="account-pickup">
            <summary>Nhận bằng tài khoản</summary>
            <form id="station-account-form">
              <div class="form-field"><label for="pickup-email">Email đăng nhập</label>
                <input id="pickup-email" name="email" type="email" maxlength="254" autocomplete="username" required>
              </div>
              <div class="form-field"><label for="pickup-password">Mật khẩu</label>
                <input id="pickup-password" name="password" type="password" maxlength="256" autocomplete="current-password" required>
              </div>
              <div class="dialog-error" id="station-account-error" role="alert"></div>
              <button type="submit" class="btn btn-soft btn-full btn-large">${icon('unlock')}Nhận hàng bằng tài khoản</button>
            </form>
          </details>` : ''}
        </div>` : `<form id="station-form"${cameraSending ? ' class="station-send-methods"' : ''}>
          ${cameraSending ? `<div class="station-scan-method">
            <button type="button" class="btn btn-soft btn-full scan-native-button" data-action="scan-native">${icon('scan')}Quét mã bằng camera</button>
            ${automaticButtons ? '<p class="field-hint">Bạn cũng có thể nhấn nút QR trên tủ để bắt đầu quét.</p>' : ''}
          </div>` : sending && automaticButtons ? '<p class="field-hint">Bạn cũng có thể nhấn nút QR trên tủ để bắt đầu quét.</p>' : ''}
          <div class="station-manual-method"><div class="form-field">
            <label for="station-code">Mã vận đơn</label>
            <div class="input-wrap">
              <input id="station-code" name="code" placeholder="${sending && testMode ? 'Ví dụ: VN1001' : 'Nhập mã vận đơn'}" required minlength="3" maxlength="64" pattern="(?:[A-Za-z0-9_]|-){3,64}" autocomplete="off" autocapitalize="characters" spellcheck="false" aria-describedby="station-code-hint">${icon('scan')}
            </div>
            <p class="field-hint" id="station-code-hint">${codeHint}</p>
          </div>
          <div class="dialog-error" id="station-error" role="alert"></div>
          <button class="btn btn-primary btn-full btn-large" type="submit">${icon(sending ? 'scan' : 'face')}${submitLabel}</button>
          </div>
        </form>`}
        ${sending ? '' : `<details class="account-pickup">
          <summary>Nhận bằng mã một lần</summary>
          <form id="pickup-otp-form">
            <div class="form-field"><label for="pickup-otp-code">Mã nhận hàng 8 chữ số</label>
              <input id="pickup-otp-code" name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{8}" maxlength="8" required>
              <p class="field-hint">Tạo mã trong tài khoản cư dân. Mã có hiệu lực trong 3 phút.</p>
            </div>
            <div class="dialog-error" id="pickup-otp-error" role="alert"></div>
            <button type="submit" class="btn btn-soft btn-full btn-large">Xác nhận mã và mở ngăn</button>
          </form>
        </details>`}
    </section>
    ${diagnosticsPanel(sending)}`;
}

function diagnosticCamera(sending) {
  if (!sending && faceEnabled && !stream) return '';
  return `<div class="diagnostic-camera">
    <button class="btn" data-action="camera">${icon(stream ? 'close' : 'camera')}${stream ? 'Tắt xem trước' : 'Kiểm tra camera'}</button>
    <p id="camera-status" class="camera-status" role="status">${esc(cameraMessage)}</p>
    ${stream ? '<div class="camera-box"><img id="camera" class="pi-camera-image" alt="Hình trực tiếp từ camera tại tủ"></div>' : ''}
  </div>`;
}

function diagnosticsPanel(sending) {
  const open = $('#station-diagnostics')?.open || false;
  return `<details class="panel diagnostics-panel" id="station-diagnostics" ${open ? 'open' : ''}><summary>${icon('sensor')}Kiểm tra thiết bị</summary><div class="panel-body"><p id="diagnostics-status" role="status">Đang lấy số đo…</p><div id="diagnostics-grid" class="diagnostics-grid"></div>${config.mode === 'hardware' ? '<section id="door1-clearance-status" class="door-clearance-status" aria-live="polite"></section>' : ''}<p class="field-hint">Mở ${esc(servoConfig.openAngle)}° · đóng ${esc(servoConfig.closedAngle)}° · tốc độ đặt ${esc(servoConfig.speedPercent)}%. Góc hiển thị là lệnh đã gửi, servo không có cảm biến phản hồi vị trí.${config.mode !== 'demo' ? ' Khi khởi động, hệ thống không tự di chuyển cửa; vị trí cơ khí cần được kiểm tra trực tiếp.' : ''}</p>${diagnosticCamera(sending)}</div></details>`;
}

function paintDiagnostics() {
  const grid = $('#diagnostics-grid'), status = $('#diagnostics-status');
  if (!grid || !diagnosticData) return;
  const d = diagnosticData;
  const buttons = d.stationButtons;
  status.textContent = `${d.source === 'gpio' ? 'Đọc GPIO thật' : 'Dữ liệu giả lập'} · ${d.ageSeconds === null ? 'chưa có mẫu' : `mẫu cách đây ${d.ageSeconds}s`}${d.stale ? ' · SỐ ĐO CŨ, chờ đo lại' : ''}${d.busy ? ' · GPIO đang xử lý, tạm chờ đo' : ''}${d.held ? ' · Có lượt giao nhận đang giữ ngăn' : ''}`;
  if (buttons?.enabled) status.textContent += ` · QR: ${buttons.qrPressed ? 'đang nhấn/giữ' : 'đã nhả'} · Face: ${buttons.facePressed ? 'đang nhấn/giữ' : 'đã nhả'}${buttons.armed ? '' : ' · NÚT CHƯA SẴN SÀNG: nhả cả hai nút; kiểm tra dây nếu vẫn báo đang giữ.'}`;
  const physical = {5:29,6:31,12:32,13:33,16:36,17:11,18:12,19:35,20:38,21:40,22:15,23:16,24:18,27:13};
  const pin = n => `BCM${n}${physical[n] ? ` / chân ${physical[n]}` : ''}`;
  const parcelThreshold = config.parcelPresenceThresholdCm;
  grid.innerHTML = d.slots.map(s => `<article class="diagnostic-slot"><h3>Ngăn ${String(s.slot).padStart(2,'0')}</h3><strong class="diagnostic-distance">${s.distance === null ? '— cm' : `${esc(s.distance)} cm`}</strong><p>${d.stale ? 'Chưa có số đo mới' : s.error ? esc(s.error) : ({empty:'Ngăn trống',occupied:'Phát hiện vật',unknown:'Ngoài ngưỡng xác nhận'})[s.occupancy]}</p><dl><dt>Servo</dt><dd>${pin(s.servo)}</dd><dt>TRIG</dt><dd>${pin(s.trig)}</dd><dt>ECHO</dt><dd>${pin(s.echo)}</dd><dt>${parcelThreshold == null ? 'Mốc trống' : 'Ngưỡng có kiện'}</dt><dd>${parcelThreshold == null ? esc(s.emptyCm) : '&lt; ' + esc(parcelThreshold)} cm</dd><dt>Góc lệnh</dt><dd>${s.angle === null ? 'Chưa phát lệnh' : `${esc(s.angle)}°`}</dd></dl>${config.mode === 'hardware' ? `<div class="diagnostic-actions"><button class="btn btn-soft" data-servo="open" data-slot="${s.slot}" ${!d.manualAllowed || actionBusy ? 'disabled' : ''}>Mở ${esc(servoConfig.openAngle)}°</button><button class="btn" data-servo="close" data-slot="${s.slot}" ${!d.manualAllowed || actionBusy ? 'disabled' : ''}>Đóng ${esc(servoConfig.closedAngle)}°</button></div>` : ''}</article>`).join('');
  const clearancePanel = $('#door1-clearance-status');
  if (clearancePanel) {
    const c = d.door1Clearance;
    const state = {clear:'Thông thoáng',blocked:'Có vật cản · đóng cửa bị chặn',unknown:'Chưa có số đo ổn định'}[c?.status] || 'Chưa có số đo';
    clearancePanel.innerHTML = `<h3>Cảm biến vùng cửa · Ngăn 01</h3><strong class="diagnostic-distance">${c?.distance == null ? '— cm' : `${esc(c.distance)} cm`}</strong><p>${d.stale ? 'Số đo cũ; chờ mẫu mới.' : esc(c?.error || state)}</p><dl><dt>Trạng thái</dt><dd>${esc(state)}</dd><dt>TRIG</dt><dd>${c ? pin(c.trig) : 'BCM23 / chân 16'}</dd><dt>ECHO</dt><dd>${c ? pin(c.echo) : 'BCM24 / chân 18'}</dd><dt>Ngưỡng chặn</dt><dd>${esc(c?.thresholdCm ?? 14)} cm</dd><dt>Đo mẫu</dt><dd>5 mẫu · dung sai 2 cm</dd></dl><p class="field-hint">Chỉ đọc cảm biến, không điều khiển servo. Đóng cửa vẫn cần thao tác riêng.</p>`;
  }
  if (user?.role === 'admin' && config.mode !== 'demo') {
    d.slots.forEach(s => {
      if (s.referenceVerified !== false) return;
      const card = grid.children[s.slot - 1];
      const actions = card.querySelector('.diagnostic-actions') || document.createElement('div');
      actions.className = 'diagnostic-actions';
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn btn-soft';
      button.dataset.servoReference = s.slot;
      button.textContent = `Tôi đã kiểm tra: cửa đóng ${servoConfig.closedAngle}°`;
      button.disabled = d.busy || actionBusy;
      actions.prepend(button);
      if (!actions.isConnected) card.append(actions);
    });
  }
}

async function pollDiagnostics() {
  if (diagnosticPolling || page !== 'station' || document.hidden) return;
  diagnosticPolling = true;
  try {
    diagnosticData = await api('station/diagnostics', {}); paintDiagnostics();
  }
  catch (error) {
    const status = $('#diagnostics-status');
    if (status) status.textContent = `Không lấy được số đo: ${error.message}`;
    document.querySelectorAll('[data-servo]').forEach(b => b.disabled = true);
  } finally { diagnosticPolling = false; }
}

async function pollStationInput() {
  if (stationInputPolling || page !== 'station' || document.hidden ||
      active || ((actionBusy || modal.open) && !buttonWorkflowBusy)) return;
  stationInputPolling = true;
  try {
    const request = await api('station/input', {});
    void handleStationInput(request);
  } catch (error) {
    console.warn('Không đọc được nút trạm:', error.message);
  } finally {
    stationInputPolling = false;
  }
}

const scanLabel = mode => mode === 'qr' ? 'Quét mã QR' : 'Quét khuôn mặt';

async function handleStationInput(request) {
  if (!request || request.mode === 'idle' || active ||
      ((actionBusy || modal.open) && !buttonWorkflowBusy)) return;
  clearTimeout(stationModeTimer);
  stationModeExpired = false;
  pendingStationButton = request;
  if (buttonWorkflowBusy) return;
  buttonWorkflowBusy = true;
  actionBusy = true;
  try {
    while (pendingStationButton && !active) {
      const selected = pendingStationButton;
      pendingStationButton = null;
      const label = scanLabel(selected.mode);
      const timeoutSeconds = selected.timeoutSeconds || stationButtonTimeout;
      stationModeTimeoutSeconds = timeoutSeconds;
      if (selected.mode === 'face') phase = 'pickup';
      else phase = 'deposit';
      try {
        if (!await stopCamera()) throw new Error(cameraMessage || 'Chưa giải phóng được camera.');
        const isQr = selected.mode === 'qr';
        showModal(`<h2 id="modal-title">${isQr ? 'Đưa mã QR vào giữa khung.' : 'Nhìn thẳng vào camera.'}</h2>
          <div class="scan-live-view"><img id="scan-live-preview" class="face-preview" alt="Hình trực tiếp từ webcam Pi để căn chỉnh khi quét" hidden>${isQr ? '<span class="scan-qr-guide" aria-hidden="true"></span>' : ''}</div>
          <p id="scan-preview-status" class="camera-status" role="status" aria-live="polite">Đang kết nối webcam Pi…</p>
          <p>${isQr ? 'Giữ trọn mã QR trong hình, đủ sáng và tránh lóa.' : 'Đứng một mình, đưa toàn bộ khuôn mặt vào hình.'}</p>
          <p class="modal-note">Đang quét, tối đa ${esc(timeoutSeconds)} giây. Quét thành công sẽ mở ngăn của bạn. Có thể nhấn nút khác để chuyển chế độ.</p>`, true);
        startScanPreview(selected);
        active = await api(selected.mode === 'qr' ? 'station/deposit-qr' : 'station/pickup-face', {sequence:selected.sequence});
        stopScanPreview();
        sessionStorage.setItem('lockerhub-operation', JSON.stringify(active));
        pendingStationButton = null;
        operationDialog(active.openError || '');
        const warning = active.openError || active.pickupWarnings?.[0];
        if (warning) {
          toast(`${label} thành công. ${warning}`, true);
        } else {
          const slots = [active, ...(active.pickupQueue || [])].map(item => String(item.slot + 1).padStart(2, '0'));
          const instruction = selected.mode === 'qr' ? 'Đặt kiện vào ngăn' : 'Lấy hàng ở ngăn';
          toast(`${label} thành công. ${instruction} ${slots.join(', ')}.`);
        }
      } catch (error) {
        if (pendingStationButton) {
          const nextLabel = scanLabel(pendingStationButton.mode).toLowerCase();
          toast(`Đã dừng lượt trước. Đang ${nextLabel}.`);
        } else {
          toast(`${label} chưa hoàn tất. ${error.message}`, true);
        }
      } finally {
        stopScanPreview();
      }
    }
  } finally {
    buttonWorkflowBusy = false;
    actionBusy = false;
    if (!active) { modal.dataset.locked = 'false'; modal.close(); render(); }
  }
}

function stopScanPreview() {
  clearTimeout(scanPreviewTimer); scanPreviewTimer = null;
  scanPreviewSequence = null;
  const picture = $('#scan-live-preview');
  if (picture) { picture.removeAttribute('src'); picture.hidden = true; }
}

function startScanPreview(selected) {
  stopScanPreview();
  scanPreviewSequence = selected.sequence;
  const poll = async () => {
    if (scanPreviewSequence !== selected.sequence || active || !buttonWorkflowBusy) return;
    try {
      const result = await api('station/scan-preview', {sequence:selected.sequence}, undefined, 3000);
      if (scanPreviewSequence !== selected.sequence || active) return;
      const picture = $('#scan-live-preview');
      const label = $('#scan-preview-status');
      if (result.frame && picture) {
        picture.src = result.frame; picture.hidden = false;
        if (label) label.textContent = selected.mode === 'qr' ? 'Camera đang bật · đang đọc mã QR…' : 'Camera đang bật · đang nhận diện khuôn mặt…';
      } else if (label) label.textContent = result.active ? 'Đang chờ hình từ webcam Pi…' : 'Đang xử lý kết quả quét…';
    } catch (error) {
      if (scanPreviewSequence === selected.sequence && error.status !== 404) {
        const label = $('#scan-preview-status');
        if (label) label.textContent = 'Chưa tải được hình trực tiếp. Đang thử lại…';
      }
    }
    if (scanPreviewSequence === selected.sequence) scanPreviewTimer = setTimeout(poll, 250);
  };
  void poll();
}

function resetExpiredStationMode() {
  if (!stationModeExpired || active || actionBusy) return;
  stationModeExpired = false;
  if (phase === 'pickup') phase = 'deposit';
  render();
  toast(`Chế độ quét đã hết ${stationModeTimeoutSeconds} giây. Nhấn lại nút để thử lại.`, true);
}

function paintAdminLive() {
  if (!adminLiveData || user?.role !== 'admin') return;
  paintRemoteOpen(adminLiveData.remoteOpen);
  const stateChanged = adminLiveData.slots.some(live => {
    const slot = data.slots.find(item => item.id + 1 === live.slot);
    return slot && (slot.code !== live.code || slot.pending !== live.pending || slot.phase !== live.phase);
  });
  if (stateChanged && !adminStateSync && !loadingState && Date.now() - adminStateSyncAt >= 5000) {
    adminStateSync = true;
    adminStateSyncAt = Date.now();
    refreshData().finally(() => { adminStateSync = false; });
  }
  const status = $('#admin-live-status');
  if (status) {
    status.textContent = `${adminLiveData.source === 'gpio' ? 'GPIO thật' : 'Giả lập'} · ${adminLiveData.ageSeconds === null ? 'chưa có mẫu siêu âm' : `mẫu cách đây ${adminLiveData.ageSeconds}s`}${adminLiveData.stale ? ' · đang chờ mẫu mới' : ''}${adminLiveData.busy ? ' · controller đang bận' : ''}`;
    const heartbeat = adminLiveData.deviceHeartbeat;
    const label = {online:'Heartbeat trực tuyến', offline:'Mất heartbeat thiết bị',
      waiting:'Đang chờ heartbeat', disabled:'Chưa cấu hình heartbeat'}[heartbeat?.status];
    if (label) status.textContent += ' · ' + label;
  }
  const commandNames = {unknown:'Chưa có lệnh điều khiển',open_commanded:'Đã gửi lệnh mở',closed_commanded:'Đã gửi lệnh đóng',intermediate_commanded:'Đã gửi góc trung gian'};
  adminLiveData.slots.forEach(slot => {
    const businessSlot = data.slots.find(item => item.id + 1 === slot.slot);
    const distance = $(`[data-admin-distance="${slot.slot}"]`);
    const angle = $(`[data-admin-angle="${slot.slot}"]`);
    const door = $(`[data-admin-door="${slot.slot}"]`);
    const card = $(`[data-admin-slot-card="${slot.slot}"]`);
    const badgeNode = $(`[data-admin-slot-badge="${slot.slot}"]`);
    if (distance) distance.innerHTML = `${icon('sensor')}${slot.distance == null ? 'Không có số đo' : `${esc(slot.distance)} cm`}`;
    if (angle) angle.innerHTML = `${icon('info')}Góc lệnh ${slot.angle == null ? 'chưa xác định' : `${esc(slot.angle)}°`}`;
    if (door) door.textContent = commandNames[slot.doorCommand] || 'Trạng thái lệnh không xác định';
    if (businessSlot) {
      const view = adminSlotView(businessSlot, slot);
      if (badgeNode) badgeNode.innerHTML = badge(view.label, view.color);
      if (card) {
        card.classList.remove('busy', 'fault', 'occupied');
        if (view.state) card.classList.add(view.state);
      }
    }
  });
  document.querySelectorAll('[data-admin-servo]').forEach(button => {
    button.disabled = config.runtimeConfig?.adminManualControl === false || !adminLiveData.adminManualAllowed || adminLiveData.busy || actionBusy;
  });
}

function paintRemoteOpen(remote) {
  const panel = $('#remote-open-panel');
  if (!panel || actionBusy || !remote) return;
  const digest = JSON.stringify(remote.requests.map(({id, status}) => [id, status]));
  if (panel.dataset.digest === digest) return;
  panel.dataset.digest = digest;
  if (!remote.enabled) {
    panel.textContent = 'Kênh yêu cầu mở từ xa đang tắt.';
    return;
  }
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  const labels = {pending:'Chờ xác nhận tại tủ', processing:'Đang xử lý', acknowledged:'Đã gửi lệnh mở',
    expired:'Hết hạn', failed:'Lỗi · kiểm tra tại tủ'};
  panel.innerHTML = `<p>Chỉ dùng cho ngăn trống. Cần quản lý kiểm tra và duyệt tại tủ.</p>
    <div class="remote-controls"><label for="remote-slot">Ngăn bảo trì</label>
    <select id="remote-slot">${[1,2,3,4].map(slot => `<option value="${slot}">Ngăn 0${slot}</option>`).join('')}</select>
    <button class="btn btn-soft" data-action="request-remote-open">Gửi yêu cầu</button></div>
    ${remote.requests.slice(0, 8).map(item => `<div class="account-row"><span>Ngăn ${esc(item.slot)} · ${esc(labels[item.status])}</span>
      ${local && item.status === 'pending' ? `<button class="btn" data-action="approve-remote-open" data-request="${esc(item.id)}">Duyệt tại tủ</button>` : ''}</div>`).join('')}`;
}

async function pollAdminLive() {
  if (adminLivePolling || user?.role !== 'admin' || !['overview','lockers'].includes(page) || document.hidden) return;
  adminLivePolling = true;
  try {
    adminLiveData = await api('admin/lockers/live');
    paintAdminLive();
  } catch (error) {
    const status = $('#admin-live-status');
    if (status) status.textContent = `Không lấy được trạng thái controller: ${error.message}`;
    document.querySelectorAll('[data-admin-servo]').forEach(button => { button.disabled = true; });
  } finally { adminLivePolling = false; }
}

function renderHelp() {
  return heading('Hướng dẫn sử dụng', 'Những điều bạn cần để bắt đầu giao nhận cùng LockerHub.', user ? `<button class="btn" data-action="dashboard">${icon('grid')}Về trang của tôi</button>` : `<button class="btn btn-primary" data-action="login">${icon('login')}Đăng nhập</button>`) + `<div class="help-grid"><section class="panel help-card">${icon('truck')}<h2>Tôi là người giao hàng</h2><ol><li>Chọn <strong>Gửi hàng</strong> tại máy trạm ở sảnh.</li><li>Quét hoặc nhập mã đã được cư dân đăng ký. Bấm kiểm tra để mở ngăn.</li><li>Đặt kiện vào đúng ngăn được chỉ định.</li><li>Rời tay và đồ vật khỏi vùng cửa. ${autoConfig.timedCloseSeconds != null ? 'Tủ gửi lệnh đóng khi bộ đếm trên LCD hết giờ.' : 'Làm theo hướng dẫn đóng cửa trên màn hình.'} Chờ tủ xác nhận.</li></ol></section><section class="panel help-card">${icon('user')}<h2>Tôi là cư dân</h2><ol><li>Đăng nhập tài khoản do ban quản lý cấp.</li><li>Chọn <strong>Đăng ký đơn hàng</strong>, nhập mã vận đơn trước khi shipper đến.</li><li>Khi đơn “Đã gửi tủ”, đến sảnh và chọn <strong>Nhận hàng</strong>.</li><li>${faceEnabled ? 'Bấm Quét mặt trên web hoặc nhấn nút quét mặt trên tủ nếu có. Nhìn vào camera, rồi lấy hàng ở các ngăn được chỉ định.' : 'Nhập mã của kiện đang trong tủ để mô phỏng nhận hàng.'} Làm theo hướng dẫn đóng cửa.</li></ol></section><section class="panel help-card">${icon('shield')}<h2>Tôi là quản lý</h2><ol><li>Xem tổng quan 4 ngăn và số đo cảm biến.</li><li>Tra cứu vận đơn, căn hộ và lịch sử giao nhận.</li><li>Ngăn “Cần kiểm tra” phải được kiểm tra thực tế trước khi cấp phát lại.</li><li>Ở production, tạo tài khoản cư dân tại máy trạm; quyền Admin và nhập mẫu mặt vẫn dùng công cụ quản trị.</li></ol></section></div><section class="help-notice"><h3>Khi cần hỗ trợ</h3><p class="no-margin">Mã không hợp lệ: kiểm tra lại với cư dân. Không nhận diện được khuôn mặt: nhìn thẳng camera, đảm bảo đủ sáng và liên hệ ban quản lý nếu chưa có mẫu mặt. Tủ đầy hoặc cảm biến báo lỗi: chờ quản lý hỗ trợ. Nếu mất mạng giữa lượt giao nhận, giữ nguyên trang và thử lại sau khi có kết nối.</p></section>`;
}

let otaPolling = false;
async function pollOtaStatus() {
  const panel = $('#ota-status');
  if (!panel || user?.role !== 'admin' || otaPolling) return;
  otaPolling = true;
  try {
    const current = await api('admin/ota', undefined, undefined, 5000);
    const label = {waiting_idle:'Chờ tủ rảnh', installing:'Đang chuyển phiên bản',
      success:'Thành công', rejected:'Đã từ chối', rolled_back:'Đã khôi phục', error:'Lỗi cập nhật'};
    const rows = [
      ['Phiên bản đang chạy', current.running || '—'],
      ['Phiên bản đích', current.target || '—'],
      ['Kết quả OTA', current.enabled ? label[current.state] || 'Chưa có lượt cập nhật' : 'Chưa bật OTA'],
      ['Chi tiết', current.detail || '—'],
      ['Cập nhật lúc', date(current.at)],
    ];
    panel.innerHTML = rows.map(([key, value]) => `<div class="account-row"><span>${key}</span><strong>${esc(value)}</strong></div>`).join('');
  } catch {
    panel.textContent = 'Chưa đọc được trạng thái cập nhật. Đang thử lại…';
  } finally {
    otaPolling = false;
  }
}

function renderSystem() {
  const runtime = config.runtimeConfig || {};
  return heading('Thông tin hệ thống.', 'Cấu hình vận hành của cụm tủ tại tòa nhà.', actions()) + banner() + `<div class="system-details"><section class="panel"><h2>Cụm tủ & kết nối</h2>${[['Tòa nhà',config.building],['Mã cụm',config.locker],['Số ngăn','4'],['Gateway',connected ? 'Đã kết nối' : 'Mất kết nối'],['Chế độ',modeLabel],['File chọn chế độ',runtime.file || 'config/lockerhub.toml'],['Lần cập nhật',date(data.updatedAt)]].map(([key,value]) => `<div class="account-row"><span>${key}</span><strong>${esc(value)}</strong></div>`).join('')}</section><section class="panel"><h2>Điều khiển & dữ liệu</h2><p>Đổi demo / hardware / production tại <strong>${esc(runtime.file || 'config/lockerhub.toml')}</strong> rồi khởi động lại gateway. Chân BCM và hiệu chuẩn phần cứng vẫn lấy từ .env.</p><div class="account-row"><span>Driver phần cứng</span><strong>${esc(runtime.hardwareDriver || (config.mode === 'demo' ? 'simulated' : 'gpio'))}</strong></div><div class="account-row"><span>Góc đóng cửa mặc định</span><strong>${esc(servoConfig.closedAngle)}°</strong></div><div class="account-row"><span>Góc mở cửa mặc định</span><strong>${esc(servoConfig.openAngle)}°</strong></div><div class="account-row"><span>Cơ sở dữ liệu</span><strong>${config.storage === 'sqlite' ? 'SQLite tại Pi · outbox Firestore' : config.mode === 'production' ? 'Cloud Firestore' : 'Dữ liệu mẫu trong RAM'}</strong></div><div class="account-row"><span>Điều khiển thủ công Admin</span><strong>${runtime.adminManualControl ? 'Đang bật · không ghi database' : 'Đang tắt'}</strong></div><div class="account-row"><span>Phân quyền</span><strong>${testMode ? 'Tài khoản thử' : 'Firebase custom claims'}</strong></div><p class="section-spacer no-margin">Lệnh Admin chỉ thực hiện tại máy trạm và không thay đổi đơn hàng. Cửa được gửi lệnh mở/đóng nhưng chưa có cảm biến xác nhận khóa.</p></section><section class="panel"><h2>Cập nhật OTA</h2><div id="ota-status">Đang đọc trạng thái cập nhật…</div></section></div>`;
}

function showModal(html, locked = false) {
  stopFaceDeviceCamera();
  modal.dataset.locked = String(locked);
  modalContent.innerHTML = html;
  if (!modal.open) {
    modal.append(toasts);
    modal.showModal();
  }
}

function closeModal() {
  if (modal.dataset.locked === 'true' || actionBusy) return;
  modal.close();
}

function loginDialog() {
  showModal(`<div class="modal-top"><div><div class="modal-logo">${icon('locker')}</div><h2 id="modal-title">Đăng nhập</h2></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="login-form"><div class="form-field"><label for="email">Email</label><input id="email" type="email" name="email" placeholder="ban@toanha.vn" autocomplete="username" required></div><div class="form-field"><label for="password">Mật khẩu</label><input id="password" type="password" name="password" placeholder="Nhập mật khẩu" autocomplete="current-password" required></div><div id="login-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">Đăng nhập</button></form>${testMode ? `<div class="demo-login"><p>TÀI KHOẢN DEMO</p><div><button class="btn btn-soft" data-demo-role="resident">${icon('user')}Cư dân · A-0601</button><button class="btn btn-soft" data-demo-role="admin">${icon('shield')}Quản lý</button></div></div>` : ''}<p class="modal-note">Tài khoản do ban quản lý cấp.</p>`);
}

async function finishLogin() {
  user = await api('me');
  authEpoch++;
  if (!await refreshData(false)) throw new Error('Đã xác thực tài khoản nhưng không tải được dữ liệu. Kiểm tra kết nối gateway và Firebase rồi thử lại.');
  modal.close();
  navigate('overview');
  toast('Đã đăng nhập. Chào mừng bạn đến LockerHub.');
}

async function signOut(notify = true) {
  adminOrderDraft = null;
  adminLiveData = null;
  authEpoch++;
  user = null;
  data = { orders: [], slots: [], events: [] };
  query = ''; filter = 'all'; orderPage = 1;
  await auth.logout();
  if (modal.dataset.locked !== 'true') modal.close();
  page = 'station';
  history.replaceState(null, '', '#station');
  render();
  if (notify) toast('Đã đăng xuất. Trạm giao nhận đã sẵn sàng.');
}

function adminOrderButtons(order) {
  const linked = data.slots.some(s => s.code === order.code || s.pending === order.code);
  const editable = ['waiting','done'].includes(order.status) && !linked;
  const reconcilable = ['deposit','pickup'].includes(order.status) && linked;
  return `<td role="cell" class="order-actions-cell"><div class="order-row-actions"><button class="text-button" data-action="admin-order-view" data-code="${esc(order.code)}">Chi tiết</button>${reconcilable ? `<button class="text-button" data-action="admin-order-reconcile" data-code="${esc(order.code)}">Đối soát</button>` : ''}${order.status === 'needs_review' ? `<button class="text-button" data-action="admin-order-resolve" data-code="${esc(order.code)}">Xử lý đơn</button>` : ''}<button class="text-button" data-action="admin-order-edit" data-code="${esc(order.code)}" ${editable ? '' : 'disabled title="Hoàn tất giao nhận hoặc đối soát trước"'}>Sửa</button><button class="text-button danger-text" data-action="admin-order-delete" data-code="${esc(order.code)}" ${editable ? '' : 'disabled title="Đơn còn liên kết ngăn tủ"'}>Xóa</button></div></td>`;
}

async function adminRecoverDialog(slotNumber) {
  actionBusy = true;
  try {
    if (!await refreshData(false)) throw new Error('Không thể tải trạng thái mới từ gateway.');
    const slot = data.slots.find(s => s.id + 1 === slotNumber);
    if (!slot) throw new Error('Không tìm thấy ngăn tủ.');
    const code = slot.pending || slot.code || '';
    const order = code ? (await api('admin/orders/' + encodeURIComponent(code))).order : null;
    if (code && !['deposit','pickup','stored'].includes(order?.status)) throw new Error('Đơn/ngăn không nhất quán; cần kiểm tra dữ liệu trước khi đóng.');
    adminRecoverDraft = {slot:slotNumber, expected_code:code, version:order?.updatedAt || '', request_id:crypto.randomUUID()};
    showModal(`<div class="modal-top"><div><h2 id="modal-title">Phục hồi ngăn ${String(slotNumber).padStart(2,'0')}</h2><p>${code ? `Đơn ${esc(code)} · ${esc(statusNames[order.status])}` : 'Không có đơn liên kết'}</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="admin-recover-form"><p>Chỉ thực hiện tại máy trạm sau khi đã lấy hết hàng ra khỏi ngăn. Lệnh đóng không xác nhận cửa đã khóa.</p><fieldset class="form-field"><legend>Vị trí cửa đang quan sát trực tiếp</legend><label class="face-consent"><input type="radio" name="observed_position" value="open" required> Cửa đang mở ở góc 0°</label><label class="face-consent"><input type="radio" name="observed_position" value="closed" required> Cửa đã đóng ở góc 140°</label><p class="field-hint">Chỉ chọn đúng vị trí nhìn thấy. Hệ thống dùng mốc này để giới hạn tốc độ lệnh đóng.</p></fieldset><div class="form-field"><label for="admin-recover-reason">Lý do xử lý</label><textarea id="admin-recover-reason" name="reason" rows="3" required minlength="5" maxlength="500" placeholder="Ví dụ: đã lấy kiện bị kẹt và kiểm tra ngăn 01"></textarea></div><label class="face-consent"><input type="checkbox" name="physically_checked" required> Tôi đã kiểm tra trực tiếp: ngăn không còn kiện hàng.</label><label class="face-consent"><input type="checkbox" name="clearance_confirmed" required> Tôi đã kiểm tra tay và vật cản đã rời khỏi đường cửa.</label><div id="admin-order-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">Gửi lệnh đóng và đối soát ngăn trống</button></form><p class="modal-note">Đơn Trong tủ hoặc Đang lấy chuyển sang Cần xử lý đơn, không tự ghi là cư dân đã nhận. Sau thao tác phải quan sát cửa thật.</p>`);
  } catch (error) { toast(error.message, true); }
  finally { actionBusy = false; }
}

async function loadAdminOrder(code, action) {
  actionBusy = true;
  try {
    const result = await api('admin/orders/' + encodeURIComponent(code));
    const order = result.order;
    const editable = ['waiting','done'].includes(order.status) && result.slot === null;
    const reconcilable = ['deposit','pickup'].includes(order.status) && result.slot !== null;
    if (['admin-order-edit','admin-order-delete'].includes(action) && !editable) throw new Error('Đơn đang giao nhận hoặc còn hàng trong tủ; hoàn tất hoặc đối soát trước.');
    if (action === 'admin-order-reconcile' && !reconcilable) throw new Error('Đơn này không ở trạng thái giao nhận cần đối soát.');
    if (action === 'admin-order-resolve' && (order.status !== 'needs_review' || result.slot !== null)) throw new Error('Đơn không ở trạng thái cần xử lý hoặc vẫn còn liên kết ngăn.');
    if (action === 'admin-order-edit') adminOrderDialog(order);
    else if (action === 'admin-order-delete') {
      adminOrderDraft = order;
      showModal(`<div class="modal-top"><h2 id="modal-title">Xóa đơn ${esc(order.code)}?</h2><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><p>Đơn của căn hộ <strong>${esc(order.apt)}</strong>, trạng thái ${esc(statusNames[order.status])}, sẽ được xóa khỏi danh sách. Nhật ký thao tác vẫn được giữ.</p><form id="admin-delete-form"><div id="admin-order-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full" type="submit">Xác nhận xóa đơn</button></form>`);
    } else if (action === 'admin-order-resolve') {
      adminOrderDraft = order;
      showModal(`<div class="modal-top"><div><h2 id="modal-title">Xử lý đơn ${esc(order.code)}</h2><p>Ngăn đã được giải phóng; cần xác minh kết quả của kiện hàng.</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="admin-review-form"><label class="face-consent"><input type="radio" name="resolution" value="done" required> Đã xác minh cư dân nhận kiện — ghi Đã nhận</label><label class="face-consent"><input type="radio" name="resolution" value="cancelled" required> Kiện thất lạc/hoàn trả — ghi Đã hủy</label><div class="form-field"><label for="admin-review-reason">Căn cứ xử lý</label><textarea id="admin-review-reason" name="reason" rows="3" required minlength="5" maxlength="500"></textarea></div><label class="face-consent"><input type="checkbox" name="case_checked" required> Tôi đã xác minh kết quả với người liên quan và kiểm tra hồ sơ.</label><div id="admin-order-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">Lưu kết quả xử lý đơn</button></form>`);
    } else if (action === 'admin-order-reconcile') {
      adminOrderDraft = order;
      const pickup = order.status === 'pickup';
      const options = pickup
        ? [['stored','Kiện vẫn trong ngăn — đưa đơn về Trong tủ'],['empty','Ngăn đã trống — đánh dấu Đã nhận và giải phóng ngăn']]
        : [['stored','Kiện đã ở trong ngăn — đánh dấu Trong tủ'],['waiting','Ngăn đang trống — đưa đơn về Chờ giao']];
      showModal(`<div class="modal-top"><div><h2 id="modal-title">Đối soát đơn ${esc(order.code)}</h2><p>Ngăn ${String(result.slot+1).padStart(2,'0')} đang bị giữ ở trạng thái ${esc(statusNames[order.status])}.</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="admin-reconcile-form"><p>Kiểm tra trực tiếp cửa, kiện và ngăn trước khi chọn kết quả:</p>${options.map(([value,label]) => `<label class="face-consent"><input type="radio" name="outcome" value="${value}" required> ${esc(label)}</label>`).join('')}<div class="form-field"><label for="admin-reconcile-reason">Lý do đối soát</label><textarea id="admin-reconcile-reason" name="reason" rows="3" required minlength="5" maxlength="500" placeholder="Ví dụ: đã kiểm tra ngăn 01, kiện vẫn còn bên trong"></textarea></div><label class="face-consent"><input type="checkbox" name="physically_checked" required> Tôi đã kiểm tra trực tiếp ngăn tủ và kiện hàng.</label><div id="admin-order-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">Xác nhận kết quả đối soát</button></form>`);
    } else {
      showModal(`<div class="modal-top"><h2 id="modal-title">Đơn ${esc(order.code)}</h2><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div>${[['Người nhận (UID)',order.uid],['Căn hộ',order.apt],['Trạng thái',statusNames[order.status]],['Ngăn tủ',result.slot === null ? '—' : String(result.slot+1).padStart(2,'0')],['Ngày tạo',date(order.createdAt)],['Cập nhật',date(order.updatedAt)]].map(([label,value]) => `<div class="account-row"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join('')}<p class="order-note">${esc(order.note || 'Chưa có ghi chú.')}</p>${editable ? `<button class="btn btn-primary btn-full" data-action="admin-order-edit" data-code="${esc(order.code)}">Chỉnh sửa đơn</button>` : reconcilable ? `<button class="btn btn-primary btn-full" data-action="admin-order-reconcile" data-code="${esc(order.code)}">Đối soát giao dịch bị gián đoạn</button>` : order.status === 'needs_review' ? `<button class="btn btn-primary btn-full" data-action="admin-order-resolve" data-code="${esc(order.code)}">Ghi kết quả xử lý đơn</button>` : '<p class="modal-note">Đơn không thể sửa hoặc xóa khi còn kiện trong tủ hoặc đã hủy.</p>'}`);
    }
  } catch (error) { toast(error.message, true); }
  finally { actionBusy = false; }
}

function adminOrderDialog(order = null) {
  adminOrderDraft = order;
  showModal(`<div class="modal-top"><div><h2 id="modal-title">${order ? 'Chỉnh sửa đơn hàng' : 'Tạo đơn hàng'}</h2><p>${order ? 'Mã vận đơn và trạng thái giao nhận được giữ theo lịch sử.' : 'Đơn mới bắt đầu ở trạng thái Chờ giao.'}</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="admin-order-form"><div class="form-field"><label for="admin-order-code">Mã vận đơn</label><input id="admin-order-code" name="code" value="${esc(order?.code || '')}" required minlength="3" maxlength="64" pattern="(?:[A-Za-z0-9_]|-){3,64}" ${order ? 'readonly' : ''}></div><div class="form-field"><label for="admin-order-recipient">Email hoặc UID cư dân</label><input id="admin-order-recipient" name="recipient" value="${esc(order?.uid || '')}" required maxlength="320" ${order?.status === 'done' ? 'readonly' : ''}><p class="field-hint">${testMode ? 'UID mẫu: demo-resident (A-0601), demo-other (B-1202).' : 'Nhập email/UID của cư dân đã được cấp quyền cho cụm tủ. Căn hộ lấy từ tài khoản.'}</p></div><div class="form-field"><label for="admin-order-note">Ghi chú</label><textarea id="admin-order-note" name="note" rows="4" maxlength="1000" placeholder="Thông tin hỗ trợ giao nhận">${esc(order?.note || '')}</textarea></div><div id="admin-order-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">${order ? 'Lưu thay đổi' : 'Tạo đơn hàng'}</button></form>`);
}

function adminAccountDialog() {
  showModal(`<div class="modal-top"><div><h2 id="modal-title">Tạo tài khoản cư dân</h2><p>Cư dân có thể đăng ký đơn và theo dõi hàng tại cụm ${esc(config.locker)}.</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="admin-account-form"><div class="form-field"><label for="admin-account-name">Họ và tên</label><input id="admin-account-name" name="name" required minlength="1" maxlength="100" autocomplete="name"></div><div class="form-field"><label for="admin-account-email">Email đăng nhập</label><input id="admin-account-email" type="email" name="email" required maxlength="254" autocomplete="off"></div><div class="form-field"><label for="admin-account-apt">Căn hộ</label><input id="admin-account-apt" name="apt" required minlength="1" maxlength="50" placeholder="Ví dụ: A-0601" autocomplete="off"></div><div class="form-field"><label for="admin-account-password">Mật khẩu tạm</label><input id="admin-account-password" type="password" name="password" required minlength="6" maxlength="128" autocomplete="new-password"><p class="field-hint">Ít nhất 6 ký tự. Gửi mật khẩu cho cư dân qua kênh riêng.</p></div><div id="admin-account-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large" type="submit">Tạo tài khoản cư dân</button></form><p class="modal-note">Chức năng này chỉ chạy ở production, tại máy trạm và không cho cấp quyền quản trị viên.</p>`);
}

async function faceDialog(message = '') {
  let enrolled = false;
  actionBusy = true;
  try {
    if (faceEnabled) enrolled = (await api('face')).enrolled;
    const faceDisabled = !faceEnabled;
    showModal(`<div class="modal-top"><div><h2 id="modal-title">Khuôn mặt của tôi</h2><p>${enrolled ? 'Đã có mẫu mặt. Đăng ký lại sẽ thay mẫu hiện tại.' : 'Chưa có mẫu mặt để xác thực khi nhận hàng.'}</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div>${faceEnabled ? portraitControls() : ''}<p>Mẫu này được gắn với tài khoản của bạn, căn hộ <strong>${esc(user.apt)}</strong>. Đứng một mình, nhìn thẳng và đủ sáng.</p>${faceDisabled ? '<p class="dialog-error">Đăng ký khuôn mặt cần chạy hardware hoặc production và đăng nhập bằng tài khoản cư dân.</p>' : ''}<label class="face-consent"><input id="face-consent" type="checkbox" ${faceDisabled ? 'disabled' : ''}> Tôi đồng ý dùng ảnh/khuôn mặt của mình để xác thực nhận hàng.</label><div class="form-field"><label for="face-photo">Hoặc chọn ảnh chân dung (JPG/PNG, tối đa 2 MB)</label><input id="face-photo" type="file" accept="image/jpeg,image/png" ${faceDisabled ? 'disabled' : ''}></div><video id="face-device-video" class="face-preview face-camera-video" autoplay playsinline hidden></video><img id="face-preview" class="face-preview" alt="Ảnh chân dung đã chọn hoặc chụp" hidden><div id="face-error" class="dialog-error" role="alert">${esc(message)}</div><div class="face-actions"><button class="btn btn-primary btn-full" type="button" data-action="face-device-camera" ${faceDisabled ? 'disabled' : ''}>${icon('camera')}Mở camera thiết bị</button><button class="btn btn-primary btn-full" type="button" data-action="face-device-capture" hidden ${faceDisabled ? 'disabled' : ''}>${icon('camera')}Chụp & đăng ký khuôn mặt</button><button class="btn btn-soft btn-full" type="button" data-action="face-device-stop" hidden ${faceDisabled ? 'disabled' : ''}>Tắt camera thiết bị</button><button class="btn btn-soft btn-full" type="button" data-action="face-upload" ${faceDisabled ? 'disabled' : ''}>${icon('upload')}Đăng ký bằng ảnh</button><button class="btn btn-soft btn-full" type="button" data-action="face-capture" ${faceDisabled ? 'disabled' : ''}>${icon('camera')}Quét webcam tại Pi</button></div><p class="modal-note">${config.mode === 'hardware' ? 'Mẫu cư dân thử lưu ở thư mục tạm riêng, không dùng FACE_DIR production. ' : ''}Camera laptop/điện thoại chỉ bật sau khi bạn đồng ý và cấp quyền; ảnh chỉ gửi khi bấm chụp. Máy chủ lưu mẫu nhận diện gắn với tài khoản, không lưu ảnh gốc. Khi nhận hàng, xác thực vẫn diễn ra tại webcam Pi ở trạm.</p>`);
    if (enrolled) modal.querySelector('.face-actions').insertAdjacentHTML('beforeend',
      '<button type="button" class="btn btn-full danger-text" data-action="face-delete">Xóa mẫu khuôn mặt</button>');
    if (faceEnabled) void refreshAccountPortrait();
  } catch (error) { toast(error.message, true); }
  finally { actionBusy = false; }
}

document.addEventListener('change', async event => {
  if (event.target.id === 'clearance-confirmed') {
    const complete = modal.querySelector('[data-action="complete"]');
    if (complete) complete.disabled = !event.target.checked;
    return;
  }
  if (event.target.id !== 'face-photo') return;
  const file = event.target.files[0], preview = $('#face-preview');
  preview.hidden = true; preview.removeAttribute('src');
  $('#face-error').textContent = '';
  if (!file) return;
  if (!['image/jpeg','image/png'].includes(file.type) || file.size > 2097152) {
    event.target.value = ''; $('#face-error').textContent = 'Chọn ảnh JPG/PNG dưới 2 MB.'; return;
  }
  try { preview.src = await readFaceFile(file); preview.hidden = false; }
  catch { $('#face-error').textContent = 'Không đọc được ảnh đã chọn.'; }
});

function readFaceFile(file) {
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function stopFaceDeviceCamera() {
  if (faceDeviceStream) {
    faceDeviceStream.getTracks().forEach(track => track.stop());
    faceDeviceStream = null;
  }
  const video = $('#face-device-video');
  if (video) {
    video.pause();
    video.srcObject = null;
    video.hidden = true;
  }
  const startButton = $('[data-action="face-device-camera"]');
  const captureButton = $('[data-action="face-device-capture"]');
  const stopButton = $('[data-action="face-device-stop"]');
  if (startButton) { startButton.hidden = false; startButton.disabled = false; }
  if (captureButton) captureButton.hidden = true;
  if (stopButton) stopButton.hidden = true;
}

function faceCameraError(error) {
  const messages = {
    NotAllowedError: 'Bạn đã chặn quyền camera. Cho phép camera trong trình duyệt rồi thử lại.',
    NotFoundError: 'Không tìm thấy camera trên thiết bị này.',
    NotReadableError: 'Camera đang được ứng dụng khác sử dụng. Đóng ứng dụng đó rồi thử lại.',
    SecurityError: 'Camera trình duyệt cần trang web chạy qua HTTPS.',
  };
  return messages[error.name] || `Không mở được camera thiết bị: ${error.message || 'hãy kiểm tra quyền camera và thử lại.'}`;
}

async function startFaceDeviceCamera() {
  const error = $('#face-error');
  const button = $('[data-action="face-device-camera"]');
  if (!$('#face-consent')?.checked) {
    error.textContent = 'Bạn cần đồng ý sử dụng khuôn mặt trước khi bật camera.';
    return;
  }
  if (!window.isSecureContext) {
    error.textContent = 'Camera trình duyệt cần mở LockerHub qua HTTPS.';
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    error.textContent = 'Trình duyệt này không hỗ trợ camera trực tiếp. Hãy chọn ảnh chân dung thay thế.';
    return;
  }
  if (faceCameraStarting || faceDeviceStream) return;
  faceCameraStarting = true;
  if (button) button.disabled = true;
  let requestedStream = null;
  try {
    requestedStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'user' }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    const video = $('#face-device-video');
    if (!modal.open || !video) {
      requestedStream.getTracks().forEach(track => track.stop());
      return;
    }
    faceDeviceStream = requestedStream;
    video.srcObject = faceDeviceStream;
    await video.play();
    video.hidden = false;
    if (button) button.hidden = true;
    const capture = $('[data-action="face-device-capture"]');
    const stop = $('[data-action="face-device-stop"]');
    if (capture) capture.hidden = false;
    if (stop) stop.hidden = false;
    if (error) error.textContent = 'Camera đang bật trên thiết bị này. Căn chỉnh khuôn mặt rồi bấm chụp để gửi mẫu.';
  } catch (exc) {
    stopFaceDeviceCamera();
    if (error) error.textContent = faceCameraError(exc);
  } finally {
    faceCameraStarting = false;
    if (button && !button.hidden) button.disabled = false;
  }
}

async function captureFaceDevicePhoto() {
  const video = $('#face-device-video');
  if (!faceDeviceStream || !video || !video.videoWidth || !video.videoHeight) {
    throw new Error('Chưa nhận được hình từ camera. Hãy chờ hình hiện rồi thử chụp lại.');
  }
  const scale = Math.min(1, 1280 / video.videoWidth, 1280 / video.videoHeight);
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
  canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Không thể xử lý ảnh từ camera thiết bị.');
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  let photo;
  for (const quality of [0.9, 0.8, 0.7, 0.6]) {
    photo = await new Promise((resolve, reject) => canvas.toBlob(
      blob => blob ? resolve(blob) : reject(new Error('Không tạo được ảnh khuôn mặt.')),
      'image/jpeg', quality,
    ));
    if (photo.size <= 2097152) break;
  }
  if (!photo || photo.size > 2097152) throw new Error('Ảnh quá lớn sau khi nén. Hãy thử lại với độ phân giải thấp hơn.');
  return new File([photo], 'face-enrollment.jpg', { type: photo.type || 'image/jpeg' });
}

async function enrollFace(source) {
  const error = $('#face-error');
  if (!$('#face-consent')?.checked) { error.textContent = 'Bạn cần đồng ý sử dụng khuôn mặt trước khi đăng ký.'; return; }
  const file = source === 'upload' ? $('#face-photo')?.files[0] : null;
  if (source === 'upload' && !file) { error.textContent = 'Chọn ảnh chân dung trước.'; return; }
  if (source === 'device' && !faceDeviceStream) { error.textContent = 'Hãy bật camera thiết bị trước.'; return; }
  if (source !== 'device') stopFaceDeviceCamera();
  actionBusy = true;
  modal.dataset.locked = 'true';
  modal.querySelectorAll('button,input').forEach(b => b.disabled = true);
  error.textContent = source === 'pi' ? 'Đang quét… Nhìn thẳng webcam USB tại Pi, tối đa 20 giây.' : 'Đang phân tích ảnh và lưu mẫu…';
  try {
    let result;
    if (source === 'pi') {
      if (!await stopCamera()) throw new Error('Chưa giải phóng được webcam Pi. Tắt camera rồi thử lại.');
      result = await api('station/face/capture', {});
    } else {
      const photo = source === 'device' ? await captureFaceDevicePhoto() : file;
      stopFaceDeviceCamera();
      const image = await readFaceFile(photo);
      if (source === 'device') {
        const preview = $('#face-preview');
        preview.src = image;
        preview.hidden = false;
      }
      result = await api('face/photo', {image:image.split(',')[1]});
    }
    modal.close(); toast(result.message);
    void refreshAccountFace();
  } catch (exc) { error.textContent = exc.message; }
  finally {
    stopFaceDeviceCamera();
    actionBusy = false; modal.dataset.locked = 'false';
    modal.querySelectorAll('button,input').forEach(b => b.disabled = false);
  }
}

function registerDialog() {
  showModal(`<div class="modal-top"><div><div class="modal-logo">${icon('package')}</div><h2 id="modal-title">Đăng ký đơn hàng</h2><p>Nhập mã trước khi người giao đến tủ.</p></div><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div><form id="register-form"><div class="form-field"><label for="register-code">Mã vận đơn</label><input id="register-code" name="code" placeholder="Ví dụ: GHN123456789" required minlength="3" maxlength="64" pattern="(?:[A-Za-z0-9_]|-){3,64}" autocomplete="off" autocapitalize="characters" spellcheck="false"><p class="field-hint">3–64 ký tự, gồm chữ, số, dấu - hoặc _. Mã đã nhận xong được đăng ký lại; mã còn đang sử dụng không được trùng.</p></div><div class="form-field"><label>Căn hộ nhận hàng</label><input value="${esc(user.apt)}" readonly aria-label="Căn hộ từ tài khoản"></div><div id="register-error" class="dialog-error" role="alert"></div><button class="btn btn-primary btn-full btn-large">${icon('plus')}Đăng ký đơn hàng</button></form><p class="modal-note">Đơn hàng được gắn với tài khoản của bạn.<br>Không cần cung cấp mật khẩu cho người giao hàng.</p>`);
}

function closeConfirmationPrompt(operationPhase) {
  return operationPhase === 'deposit'
    ? 'Đặt kiện xong, hãy xác nhận an toàn rồi bấm Hoàn tất & đóng cửa.'
    : 'Lấy kiện xong, hãy xác nhận an toàn rồi bấm Hoàn tất & đóng cửa.';
}

function pickupGroup() {
  const automaticDemo = config.mode === 'demo' && autoConfig.enabled;
  const queue = active.phase === 'pickup' && !automaticDemo ? active.pickupQueue || [] : [];
  return [active, ...queue.filter(operation => !operation.openError)];
}

const groupClosePrompt = 'Lấy hết kiện và kiểm tra vùng cửa của tất cả các ngăn trên trước khi bấm Hoàn tất & đóng các ngăn.';

function operationDialog(error = '') {
  if (!active) return;
  operationUncertain = false;
  lastOperationError = error;
  const depositing = active.phase === 'deposit';
  const group = error ? [active] : pickupGroup();
  const grouped = group.length > 1;
  const slotNumbers = group.map(operation => String(operation.slot + 1).padStart(2, '0')).join(' · ');
  const automaticDemo = config.mode === 'demo' && autoConfig.enabled;
  const timedClose = autoConfig.timedCloseSeconds != null;
  const automatic = automaticDemo || timedClose;
  const batchInstruction = automatic ? 'Lấy kiện ở các ngăn được hiển thị.' : 'Lấy hết hàng rồi làm theo hướng dẫn đóng từng ngăn.';
  const batchNote = !grouped && active.openedSlots?.length > 1
    ? `<p class="transaction-instruction">Các ngăn trong lượt nhận: <strong>${active.openedSlots.map(n => String(n).padStart(2,'0')).join(', ')}</strong>. ${batchInstruction}</p>` : '';
  const clearanceDistance = active.clearanceDistanceCm;
  const clearanceBlocked = clearanceDistance != null && clearanceDistance < autoConfig.clearDistanceCm;
  const demoControls = config.mode === 'demo'
    ? `<button class="btn btn-soft" data-action="demo-parcel" ${clearanceDistance != null ? 'disabled' : ''}>${depositing ? 'Mô phỏng đặt kiện' : 'Mô phỏng lấy kiện'}</button><button class="btn btn-soft" data-action="demo-clearance" data-blocked="${!clearanceBlocked}" ${clearanceDistance == null ? 'disabled' : ''}>${clearanceBlocked ? 'Mô phỏng vùng cửa thông thoáng' : 'Mô phỏng vật cản'}</button>`
    : '';
  showModal(`<div class="step-caption">${depositing ? 'GỬI HÀNG' : 'NHẬN HÀNG'}${grouped ? '' : ' · ' + esc(active.code)}</div>
    <h2 id="modal-title">${error ? 'Cần xử lý ngăn tủ' : depositing ? 'Đặt kiện vào ngăn' : grouped ? 'Lấy hết hàng ở các ngăn' : 'Lấy kiện khỏi ngăn'}</h2>
    <div class="transaction-number${grouped ? ' batch-slots' : ''}"><span>${grouped ? 'Các ngăn' : 'Ngăn'}</span> ${slotNumbers}</div>
    ${timedClose ? `<div class="auto-close-box"><strong>Tủ gửi lệnh đóng sau ${esc(autoConfig.timedCloseSeconds)} giây từ lúc mở từng ngăn.</strong><p id="operation-state" role="status" aria-live="polite">${depositing ? 'Đặt kiện và rời tay khỏi vùng cửa.' : 'Lấy kiện và rời tay khỏi vùng cửa.'}</p></div>` : automaticDemo ? `<div class="auto-close-box"><strong>Đếm ngược ${esc(autoConfig.holdSeconds)} giây ${depositing ? 'khi kiện và vùng cửa đã ổn định' : 'từ lúc mở ngăn'}</strong><p id="operation-state" role="status" aria-live="polite">${depositing ? 'Đang chờ cảm biến vùng cửa…' : 'Đang đếm ngược. Hãy lấy kiện ra.'}</p><small>Cửa mô phỏng tự đóng khi hết giờ, kiện đã được xử lý và vùng cửa thông thoáng.</small></div>` : `<p id="operation-state" role="status">${grouped ? groupClosePrompt : closeConfirmationPrompt(active.phase)}</p>`}
    ${error ? `<div class="dialog-error" role="alert">${esc(error)}<br>Hãy bấm Mở lại ngăn, xử lý kiện hàng rồi mới đóng lại.</div>` : ''}
    <div class="transaction-actions">${error ? `<button class="btn btn-primary btn-full btn-large" data-action="reopen">${icon('unlock')}Mở lại ngăn để xử lý</button>` : `${demoControls}${automatic ? '' : `<button class="btn btn-primary btn-full btn-large" data-action="complete">${icon('lock')}${grouped ? 'Hoàn tất & đóng các ngăn' : 'Hoàn tất & đóng cửa'}</button>`}`}</div>
    <p class="modal-note">${config.mode === 'demo' ? 'Nút mô phỏng vật cản giữ cửa mở.' : 'Hệ thống kiểm tra cảm biến ba lần trước khi ghi nhận thành công. Không rời trạm khi lượt chưa hoàn tất.'}</p>`, true);
  modal.querySelector('.step-caption').insertAdjacentHTML('afterend', batchNote);
  if (active.pickupWarnings?.length) modal.querySelector('.transaction-actions').insertAdjacentHTML('beforebegin', `<p class="dialog-error">${esc(active.pickupWarnings.join(' '))}</p>`);
  if (config.mode !== 'demo' && !automatic) {
    const scope = grouped ? 'tất cả các cửa trên' : 'cửa';
    modal.querySelector('.transaction-actions').insertAdjacentHTML('beforebegin', `<label class="face-consent clearance-confirmation"><input id="clearance-confirmed" type="checkbox"> Tôi đã kiểm tra tay và vật cản đã rời khỏi quỹ đạo ${scope}.</label>`);
    const complete = modal.querySelector('[data-action="complete"]');
    if (complete) complete.disabled = true;
  }
  if (!operationTimer && !operationPolling) scheduleOperationStatus();
}

function operationUncertainDialog(message) {
  if (!active) return;
  operationUncertain = true;
  showModal(`<div class="step-caption">${active.phase === 'deposit' ? 'GỬI HÀNG' : 'NHẬN HÀNG'} · ${esc(active.code)}</div><h2 id="modal-title">Đang kiểm tra trạng thái ngăn.</h2><div class="transaction-number">${String(active.slot + 1).padStart(2,'0')}</div><div class="dialog-error" role="alert">${esc(message)}</div><p id="operation-state" role="status" aria-live="polite">Tủ có thể vẫn đang xử lý lệnh trước. Không bấm đóng hoặc mở lại cho đến khi xác định được kết quả.</p><div class="transaction-actions"><button class="btn btn-primary btn-full btn-large" data-action="operation-check">${icon('refresh')}Kiểm tra lại trạng thái</button></div><p class="modal-note">Giữ nguyên tab. Nếu trạng thái không cập nhật, liên hệ quản lý để kiểm tra trực tiếp và đối soát đơn.</p>`, true);
  if (!operationTimer && !operationPolling) scheduleOperationStatus();
}

function scheduleOperationStatus() {
  clearTimeout(operationTimer);
  operationTimer = setTimeout(pollOperationStatus, 1000);
}

async function finishOperation(result, continueBatch = false) {
  const queue = active?.pickupQueue || [];
  const openedSlots = active?.openedSlots;
  const pickupWarnings = active?.pickupWarnings;
  if (result.status === 'completed' && queue.length) {
    active = {...queue[0], pickupQueue:queue.slice(1), openedSlots, pickupWarnings};
    sessionStorage.setItem('lockerhub-operation', JSON.stringify(active));
    clearTimeout(operationTimer); operationTimer = null;
    if (continueBatch) return true;
    operationDialog(active.openError || '');
    toast(`${result.message} Tiếp tục xử lý ngăn ${active.slot + 1}.`);
    return;
  }
  if (queue.length) {
    operationUncertainDialog('Phiên của một ngăn không còn hiệu lực. Còn ngăn khác trong lượt nhận; liên hệ quản lý kiểm tra trước khi tiếp tục.');
    return;
  }
  active = null;
  operationUncertain = false;
  stationModeExpired = false;
  clearTimeout(stationModeTimer); stationModeTimer = null;
  clearTimeout(operationTimer); operationTimer = null;
  sessionStorage.removeItem('lockerhub-operation');
  modal.dataset.locked = 'false'; modal.close();
  toast(result.message);
  await refreshData(false); render();
}

async function pollOperationStatus() {
  operationTimer = null;
  if (!active) return;
  if (actionBusy || operationPolling) { scheduleOperationStatus(); return; }
  operationPolling = true;
  const ticket = active.ticket;
  try {
    const result = await api('station/status', {ticket}, undefined, 5000);
    if (actionBusy || !active || active.ticket !== ticket) return;
    if (result.status === 'completed') { await finishOperation(result); return; }
    if (operationUncertain && result.status === 'opened') { operationDialog(); return; }
    const label = $('#operation-state');
    if (label) label.textContent = result.status === 'held' ? result.message : result.status === 'closing'
      ? 'Đang đóng cửa và kiểm tra kiện…'
      : result.timedCloseRemainingSeconds != null ? `Ngăn ${String(active.slot + 1).padStart(2, '0')} · Còn ${result.timedCloseRemainingSeconds} giây`
      : result.countdownSeconds != null ? (result.countdownSeconds ? `Còn ${result.countdownSeconds} giây` : 'Đã hết giờ. Đang chờ lấy kiện và vùng cửa thông thoáng.')
      : result.autoClose ? `${result.clearanceDistanceCm == null ? 'Chưa có số đo vùng cửa' : result.clearanceDistanceCm < result.clearDistanceCm ? `Có vật cản: ${result.clearanceDistanceCm} cm` : `Vùng cửa thoáng: ${result.clearanceDistanceCm} cm`} · Ổn định: ${result.elapsed || 0}/${result.holdSeconds} giây`
      : !lastOperationError && pickupGroup().length > 1 ? groupClosePrompt : closeConfirmationPrompt(active.phase);
    if (result.status === 'error' && result.message !== lastOperationError) operationDialog(result.message);
  } catch (error) {
    if (actionBusy || !active || active.ticket !== ticket) return;
    if (error.status === 404) {
      await finishOperation({message:error.message});
    } else {
      const label = $('#operation-state');
      if (label) label.textContent = error.message + ' Giữ nguyên tab để tự thử lại.';
    }
  } finally {
    operationPolling = false;
    if (active) scheduleOperationStatus();
  }
}

async function scanAtStation(mode) {
  let request = null;
  actionBusy = true;
  try {
    request = await api('station/scan-mode', {mode});
  } catch (error) { toast(`${scanLabel(mode)} chưa bắt đầu. ${error.message}`, true); }
  finally { actionBusy = false; }
  if (request) await handleStationInput(request);
}

function setCameraPending(value) {
  cameraPending = value;
  document.querySelectorAll('[data-action="camera"]').forEach(button => { button.disabled = value; });
}

async function toggleCamera() {
  if (cameraPending) return;
  if (!config.camera) { toast('Gateway đang chạy mã cũ. Khởi động lại gateway trên Pi rồi tải lại trang để dùng webcam Pi.',true); return; }
  if (stream) {
    setCameraPending(true);
    try { await stopCamera(); render(); } finally { setCameraPending(false); }
    return;
  }
  setCameraPending(true);
  try {
    const session = await api('station/camera/start', {});
    stream = session;
    cameraMessage = 'Đã kết nối webcam USB tại Pi. Đưa QR vào khung hình.';
    cameraImage = ''; lastCameraCode = ''; clientBarcodeDetector = null;
    if (page !== 'station' || !$('#station-diagnostics')?.open) { await stopCamera(); return; }
    // Optional barcode 1D decoding reads the Pi image; it never opens a browser camera.
    if ('BarcodeDetector' in window) {
      try {
        const formats = (await BarcodeDetector.getSupportedFormats()).filter(f => ['code_128','code_39','ean_13','ean_8','itf','upc_a'].includes(f));
        if (formats.length) clientBarcodeDetector = new BarcodeDetector({formats});
      } catch { /* QR decoding is always done by OpenCV on the Pi. */ }
    }
    render();
    pollPiCamera(session);
  } catch (error) {
    cameraMessage = error.message;
    render(); toast(cameraMessage,true);
  } finally { setCameraPending(false); }
}

function attachCamera() {
  const picture = $('#camera');
  if (picture && stream && cameraImage) picture.src = cameraImage;
}

function acceptCameraCode(code) {
  const input = $('#station-code');
  if (!input || code === lastCameraCode || !/^[A-Z0-9_-]{3,64}$/.test(code)) return;
  input.value = code;
  lastCameraCode = code;
  toast('Đã đọc mã ' + code + '. Kiểm tra và bấm mở ngăn.');
}

async function pollPiCamera(session) {
  if (!stream || stream.ticket !== session.ticket || page !== 'station') return;
  try {
    const result = await api('station/camera/frame', {ticket:session.ticket});
    if (!stream || stream.ticket !== session.ticket) return;
    cameraMessage = result.message;
    if (result.frame) { cameraImage = result.frame; attachCamera(); }
    const picture = $('#camera');
    if (result.code && !actionBusy && !modal.open) acceptCameraCode(result.code);
    else if (!result.raw && clientBarcodeDetector && picture && !actionBusy && !modal.open) {
      try {
        await picture.decode();
        const codes = await clientBarcodeDetector.detect(picture);
        const code = codes[0]?.rawValue?.trim().toUpperCase();
        if (code) { acceptCameraCode(code); cameraMessage = 'Đã đọc barcode từ hình webcam Pi.'; }
      } catch { /* An undecodable barcode does not interrupt the QR preview. */ }
    }
    if ($('#camera-status')) $('#camera-status').textContent = cameraMessage;
  } catch (error) {
    if (!stream || stream.ticket !== session.ticket) return;
    await stopCamera();
    cameraMessage = error.message;
    if (page === 'station' && !actionBusy) render();
    toast(error.message,true);
    return;
  }
  if (stream?.ticket === session.ticket) cameraPollTimer = setTimeout(() => pollPiCamera(session), 350);
}

async function stopCamera(keepalive = false) {
  const session = stream;
  stream = null; cameraImage = ''; clientBarcodeDetector = null;
  clearTimeout(cameraPollTimer); cameraPollTimer = null;
  $('#camera')?.closest('.camera-box')?.remove();
  if (!session) return true;
  try {
    const response = await fetch('/api/station/camera/stop', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({ticket:session.ticket}), keepalive,
    });
    if (!response.ok && response.status !== 404) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || 'Chưa giải phóng được webcam Pi.');
    }
    cameraMessage = 'Webcam Pi đã tắt.';
    return true;
  } catch (error) {
    cameraMessage = error.message;
    return false;
  }
}

async function refreshData(redraw = true) {
  if (!user || loadingState) return false;
  loadingState = true;
  const epoch = authEpoch;
  try {
    const next = await api('state');
    if (epoch !== authEpoch || !user) return false;
    data = { orders: next.orders || [], slots: next.slots || [], events: next.events || [], updatedAt: next.updatedAt };
    setConnected(true);
    if (redraw && !modal.open && !['station','account'].includes(page) && !$('#order-search')?.matches(':focus')) render();
    return true;
  } catch (error) { setConnected(false); if (redraw) toast(error.message, true); return false; }
  finally { loadingState = false; }
}

function navigate(target) {
  if (actionBusy || active) { if (active) operationDialog(); return; }
  const menuWasOpen = mobileMenu.getAttribute('aria-expanded') === 'true';
  mobileMenu.setAttribute('aria-expanded', 'false');
  const allowed = user?.role === 'viewer' ? ['overview','help'] :
    ['station','help', ...(user ? ['overview','orders'] : []), ...(user?.role === 'resident' ? ['account'] : []), ...(user?.role === 'admin' ? ['lockers','activity','system'] : [])];
  page = allowed.includes(target) ? target : allowed[0];
  query = ''; filter = 'all'; orderPage = 1;
  history.replaceState(null, '', '#' + page);
  render();
  if (menuWasOpen) $('#main').focus({preventScroll: true});
  window.scrollTo({ top: 0 });
}

const mobileMenu = $('#mobile-menu');
mobileMenu.addEventListener('click', () => {
  mobileMenu.setAttribute('aria-expanded', String(mobileMenu.getAttribute('aria-expanded') !== 'true'));
});
$('.sidebar').addEventListener('keydown', event => {
  if (event.key !== 'Escape' || mobileMenu.getAttribute('aria-expanded') !== 'true') return;
  mobileMenu.setAttribute('aria-expanded', 'false');
  mobileMenu.focus();
});

function exportCSV() {
  const orders = filteredOrders();
  const safe = value => { const s = String(value ?? ''); return '"' + (/^[=+@\-\t\r\n]/.test(s) ? "'" : '') + s.replace(/"/g,'""') + '"'; };
  const rows = [['Mã vận đơn','Căn hộ','Trạng thái','Đăng ký','Cập nhật'], ...orders.map(o => [o.code,o.apt,statusNames[o.status],date(o.createdAt),date(o.updatedAt)])];
  const blob = new Blob(['\uFEFF' + rows.map(row => row.map(safe).join(',')).join('\r\n')], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url; link.download = `LockerHub-${new Date().toISOString().slice(0,10)}.csv`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(`Đã xuất ${orders.length} đơn hàng.`);
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button, a');
  if (!button) return;
  if (actionBusy) { event.preventDefault(); return; }
  if (button.dataset.servoReference) {
    if (!window.confirm('Bạn đã kiểm tra trực tiếp cửa/chốt của ngăn này đang ở vị trí đóng, không có tay hoặc vật cản? Thao tác này chỉ ghi mốc góc, chưa quay servo.')) return;
    actionBusy = true;
    button.disabled = true;
    try {
      const result = await api('station/servo-reference', {slot:Number(button.dataset.servoReference), physically_checked:true});
      toast(result.message);
    } catch (error) { toast(error.message, true); }
    finally { actionBusy = false; await pollDiagnostics(); }
    return;
  }
  if (button.dataset.adminServo) {
    const closing = button.dataset.adminServo === 'close';
    if (closing && !window.confirm('Bạn đã kiểm tra trực tiếp tay và vật cản đã rời vùng cửa?')) return;
    const slot = Number(button.dataset.slot);
    const live = adminLiveData?.slots?.find(item => item.slot === slot);
    let observedPosition = null;
    if (closing && live?.maintenanceOpen && !live.referenceVerified) {
      const position = window.prompt('Sau khi quan sát cửa, nhập MO nếu cửa đang mở hoặc DONG nếu cửa đã đóng.');
      observedPosition = {MO:'open', DONG:'closed'}[position?.trim().toUpperCase()];
      if (!observedPosition) return;
    }
    actionBusy = true;
    document.querySelectorAll('[data-admin-servo]').forEach(item => { item.disabled = true; });
    try {
      const result = await api('admin/lockers/manual', {
        slot,
        action:button.dataset.adminServo,
        clearance_confirmed:closing,
        observed_position:observedPosition,
      });
      toast(`${result.message} Quan sát cửa thực tế để xác nhận.`);
    } catch (error) { toast(error.message, true); }
    finally { actionBusy = false; await pollAdminLive(); }
    return;
  }
  if (button.dataset.servo) {
    actionBusy = true;
    document.querySelectorAll('[data-servo]').forEach(b => b.disabled = true);
    try {
      const result = await api('station/servo-test', {slot:Number(button.dataset.slot), action:button.dataset.servo});
      toast(result.message);
    } catch (error) { toast(error.message, true); }
    finally { actionBusy = false; await pollDiagnostics(); }
    return;
  }
  if (button.dataset.demoRole) {
    actionBusy = true; button.disabled = true;
    try {
      const result = await api('demo/login', {role:button.dataset.demoRole});
      auth.setDemoToken(result.token);
      await finishLogin();
    } catch (error) { await auth.logout(); user = null; data = {orders:[],slots:[],events:[]}; page = 'station'; render(); $('#login-error').textContent = error.message; }
    finally { actionBusy = false; button.disabled = false; if (user) navigate('overview'); }
    return;
  }
  if (button.dataset.phase) {
    phase = button.dataset.phase;
    render();
    $(`[data-phase="${phase}"]`).focus({preventScroll: true});
    return;
  }
  if (button.dataset.filter) {
    filter = button.dataset.filter; orderPage = 1;
    document.querySelectorAll('[data-filter]').forEach(b => { b.classList.toggle('active',b.dataset.filter === filter); b.setAttribute('aria-pressed',b.dataset.filter === filter); });
    $('#table-region').innerHTML = tableRows(page === 'overview' && user?.role === 'admin');
    return;
  }
  const action = button.dataset.action;
  if (!action) return;
  if ((action === 'portrait-save' || action === 'portrait-delete') && user?.role === 'resident') {
    const input = $('#account-portrait-file');
    const deleting = action === 'portrait-delete';
    const file = input?.files[0];
    if (deleting && !window.confirm('Xóa ảnh chân dung của tài khoản này?')) return;
    if (!deleting && (!file || file.size > 2097152)) {
      toast('Chọn ảnh JPG hoặc PNG, tối đa 2 MB.', true);
      return;
    }
    actionBusy = true;
    button.disabled = true;
    try {
      const result = deleting ? await api('face/portrait', undefined, 'DELETE')
        : await api('face/portrait', {image:(await readFaceFile(file)).split(',')[1]}, 'PUT');
      input.value = '';
      await refreshAccountPortrait();
      toast(result.message);
    } catch (error) { toast(portraitError(error), true); }
    finally { actionBusy = false; button.disabled = false; }
    return;
  }
  if (action === 'issue-pickup-otp' && user?.role === 'resident') {
    button.disabled = true;
    try {
      const result = await api('pickup/otp', {});
      showModal(`<div class="modal-top"><h2 id="modal-title">Mã nhận hàng một lần</h2><button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div>
        <div class="transaction-number batch-slots">${esc(result.code)}</div>
        <p>Tại trạm, chọn Nhận bằng mã một lần. Mã dùng được trong ${esc(result.expiresIn)} giây.</p>`);
    } catch (error) { toast(error.message, true); }
    finally { button.disabled = false; }
    return;
  }
  if (['request-remote-open','approve-remote-open'].includes(action) && user?.role === 'admin') {
    const approving = action === 'approve-remote-open';
    if (approving && !window.confirm('Bạn đang ở tủ, ngăn trống và vùng cửa không có người hay vật cản?')) return;
    actionBusy = true;
    button.disabled = true;
    try {
      const result = approving
        ? await api('station/remote-open/' + encodeURIComponent(button.dataset.request), {physically_checked:true})
        : await api('admin/remote-open', {slot:Number($('#remote-slot').value)});
      toast(approving ? result.message : 'Đã gửi yêu cầu. Chờ quản lý tại tủ xác nhận.');
    } catch (error) { toast(error.message, true); }
    finally { actionBusy = false; button.disabled = false; await pollAdminLive(); }
    return;
  }
  if (action === 'face-delete' && user?.role === 'resident') {
    if (!window.confirm('Xóa mẫu mặt của tài khoản này?')) return;
    actionBusy = true;
    try {
      const result = await api('face', undefined, 'DELETE');
      modal.close();
      toast(result.message);
      void refreshAccountFace();
    } catch (error) { toast(error.message, true); }
    finally { actionBusy = false; }
    return;
  }
  if (action === 'dev-reset' && user?.role === 'admin' && config.devResetEnabled) {
    if (!window.confirm('RESET DEV: Bạn đã lấy hết hàng khỏi CẢ BỐN NGĂN và kiểm tra cửa trực tiếp? Các đơn đang gửi/đang lấy/trong tủ sẽ về Chờ giao. Không quay servo; giữ tài khoản, mẫu mặt và lịch sử.')) return;
    const confirmation = window.prompt('Nhập RESET để giải phóng trạng thái ngăn và đưa các đơn liên kết về Chờ giao:');
    if (confirmation !== 'RESET') return;
    actionBusy = true; button.disabled = true;
    try {
      const result = await api('admin/dev/reset', {confirmation, physically_checked:true});
      active = null; operationUncertain = false;
      clearTimeout(operationTimer); operationTimer = null;
      clearTimeout(stationModeTimer); stationModeTimer = null;
      sessionStorage.removeItem('lockerhub-operation');
      modal.dataset.locked = 'false'; modal.close();
      toast(result.message);
      await refreshData(false); render();
    } catch (error) { toast(error.message + ' Tải lại trạng thái trước khi thử lại.', true); await refreshData(); }
    finally { actionBusy = false; button.disabled = false; }
    return;
  }
  if (action === 'admin-account-new' && user?.role === 'admin' && config.mode === 'production') adminAccountDialog();
  if (action === 'admin-order-new' && user?.role === 'admin') adminOrderDialog();
  if (action === 'admin-recover-empty' && user?.role === 'admin') await adminRecoverDialog(Number(button.dataset.slot));
  if (['admin-order-view','admin-order-edit','admin-order-delete','admin-order-reconcile','admin-order-resolve'].includes(action) && user?.role === 'admin') await loadAdminOrder(button.dataset.code, action);
  if (action === 'face-profile' && user?.role === 'resident') await faceDialog();
  if (action === 'face-device-camera') await startFaceDeviceCamera();
  if (action === 'face-device-stop') stopFaceDeviceCamera();
  if (action === 'face-device-capture') await enrollFace('device');
  if (action === 'face-upload') await enrollFace('upload');
  if (action === 'face-capture') await enrollFace('pi');
  if (action === 'login') loginDialog();
  if (action === 'close-modal') closeModal();
  if (action === 'logout') await signOut();
  if (action === 'dashboard') navigate('overview');
  if (action === 'resident-pickup' && user?.role === 'resident') {
    if (active) { operationDialog(); return; }
    phase = 'pickup';
    navigate('station');
  }
  if (action === 'help') navigate('help');
  if (action === 'register' && user?.role === 'resident') registerDialog();
  if (action === 'camera') await toggleCamera();
  if (action === 'scan-native') await scanAtStation('qr');
  if (action === 'scan-face') await scanAtStation('face');
  if (action === 'demo-parcel' && active) {
    button.disabled = true;
    try { const result = await api('demo/parcel', {ticket:active.ticket}); active.clearanceDistanceCm = result.clearanceDistanceCm; toast(result.message); operationDialog(); }
    catch (error) { toast(error.message,true); }
    finally { button.disabled = false; }
  }
  if (action === 'demo-clearance' && active) {
    button.disabled = true;
    try {
      const result = await api('demo/clearance', {ticket:active.ticket, blocked:button.dataset.blocked === 'true'});
      active.clearanceDistanceCm = result.clearanceDistanceCm;
      toast(result.message);
      operationDialog(active.openError || '');
    } catch (error) { toast(error.message,true); }
    finally { button.disabled = false; }
  }
  if (action === 'refresh') { button.disabled = true; if (await refreshData()) toast('Đã cập nhật dữ liệu.'); button.disabled = false; }
  if (action === 'export') exportCSV();
  if (action === 'prev-page' || action === 'next-page') { orderPage += action === 'next-page' ? 1 : -1; $('#table-region').innerHTML = tableRows(); }
  if (action === 'operation-check' && active) {
    clearTimeout(operationTimer); operationTimer = null;
    await pollOperationStatus();
    return;
  }
  if ((action === 'complete' || action === 'reopen') && active) {
    if (action === 'complete' && config.mode !== 'demo' && !$('#clearance-confirmed')?.checked) return;
    const count = action === 'complete' ? pickupGroup().length : 1;
    actionBusy = true;
    modal.querySelectorAll('button').forEach(b => b.disabled = true);
    const confirmation = $('#clearance-confirmed');
    if (confirmation) confirmation.disabled = true;
    try {
      if (action === 'complete') {
        for (let i = 0; i < count; i++) {
          const label = $('#operation-state');
          if (label) label.textContent = `Đang đóng ngăn ${String(active.slot + 1).padStart(2, '0')} và kiểm tra kiện…`;
          const result = await api('station/complete', {ticket:active.ticket, clearance_confirmed:config.mode !== 'demo'}, undefined, 20000);
          const advanced = await finishOperation(result, i < count - 1);
          if (!advanced) break;
        }
      } else {
        await api('station/reopen', {ticket:active.ticket}, undefined, 20000);
        operationDialog();
        toast('Đã gửi lệnh mở lại ngăn. Kiểm tra kiện trước khi đóng.');
      }
    } catch (error) {
      if (error.uncertain) operationUncertainDialog(error.message);
      else operationDialog(error.message);
    }
    finally {
      actionBusy = false;
      modal.querySelectorAll('button').forEach(b => b.disabled = false);
      if (confirmation?.isConnected) confirmation.disabled = false;
      const complete = modal.querySelector('[data-action="complete"]');
      if (complete && config.mode !== 'demo') complete.disabled = !$('#clearance-confirmed')?.checked;
    }
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['login-form','register-form','station-form','pickup-otp-form','station-account-form','admin-account-form','admin-order-form','admin-delete-form','admin-reconcile-form','admin-recover-form','admin-review-form'].includes(form.id)) return;
  event.preventDefault();
  if (actionBusy) return;
  const fields = new FormData(form);
  const errorNode = $('#' + ({'login-form':'login-error','register-form':'register-error','station-form':'station-error','pickup-otp-form':'pickup-otp-error','station-account-form':'station-account-error','admin-account-form':'admin-account-error','admin-order-form':'admin-order-error','admin-delete-form':'admin-order-error','admin-reconcile-form':'admin-order-error','admin-recover-form':'admin-order-error','admin-review-form':'admin-order-error'}[form.id]));
  errorNode.textContent = '';
  actionBusy = true;
  const submit = $('button[type="submit"], button:not([type])', form);
  const original = submit.innerHTML;
  submit.disabled = true; submit.innerHTML = '<span class="spinner"></span> Đang xử lý…';
  try {
    if (form.id === 'admin-account-form') {
      const result = await api('admin/accounts', {
        name:fields.get('name').trim(), email:fields.get('email').trim(),
        apt:fields.get('apt').trim(), password:fields.get('password'),
      });
      form.reset(); modal.close();
      toast(`Đã tạo tài khoản ${result.email} cho căn hộ ${result.apt}.`);
    } else if (form.id === 'admin-order-form') {
      const payload = {recipient:fields.get('recipient').trim(), note:fields.get('note').trim()};
      if (adminOrderDraft) payload.version = adminOrderDraft.updatedAt;
      else payload.code = fields.get('code').trim();
      await api(adminOrderDraft ? 'admin/orders/' + encodeURIComponent(adminOrderDraft.code) : 'admin/orders', payload, adminOrderDraft ? 'PATCH' : 'POST');
      modal.close(); adminOrderDraft = null; toast('Đã lưu đơn hàng.'); await refreshData(false);
    } else if (form.id === 'admin-delete-form') {
      await api('admin/orders/' + encodeURIComponent(adminOrderDraft.code), {version:adminOrderDraft.updatedAt}, 'DELETE');
      modal.close(); adminOrderDraft = null; toast('Đã xóa đơn hàng.'); await refreshData(false);
    } else if (form.id === 'admin-review-form') {
      const result = await api('admin/orders/' + encodeURIComponent(adminOrderDraft.code) + '/resolve-review',
        {resolution:fields.get('resolution'), version:adminOrderDraft.updatedAt,
         reason:fields.get('reason').trim(), case_checked:fields.get('case_checked') === 'on'});
      modal.close(); adminOrderDraft = null; toast('Đã cập nhật đơn: ' + (statusNames[result.status] || result.status)); await refreshData(false);
    } else if (form.id === 'admin-recover-form') {
      const result = await api('admin/lockers/recover-empty', {...adminRecoverDraft,
        reason:fields.get('reason').trim(), physically_checked:fields.get('physically_checked') === 'on',
        clearance_confirmed:fields.get('clearance_confirmed') === 'on',
        observed_position:fields.get('observed_position')});
      modal.close(); adminRecoverDraft = null; await refreshData(false); toast(result.message);
    } else if (form.id === 'admin-reconcile-form') {
      const payload = {outcome:fields.get('outcome'), reason:fields.get('reason').trim(),
        physically_checked:fields.get('physically_checked') === 'on', version:adminOrderDraft.updatedAt};
      const result = await api('admin/orders/' + encodeURIComponent(adminOrderDraft.code) + '/reconcile', payload);
      modal.close(); adminOrderDraft = null;
      toast('Đã đối soát đơn về trạng thái ' + (statusNames[result.status] || result.status) + '.');
      await refreshData(false);
    } else if (form.id === 'login-form') {
      await auth.login(fields.get('email'), fields.get('password'));
      await finishLogin();
    } else if (form.id === 'register-form') {
      const result = await api('register',{code:fields.get('code').trim().toUpperCase()});
      modal.close(); toast(result.message); await refreshData(false);
    } else if (form.id === 'station-account-form' || form.id === 'pickup-otp-form') {
      if (!await stopCamera()) throw new Error(cameraMessage || 'Chưa giải phóng được webcam Pi.');
      active = form.id === 'pickup-otp-form'
        ? await api('station/pickup-otp', {code:fields.get('code')})
        : await api('station/pickup-account', {email:fields.get('email'), password:fields.get('password')});
      form.reset();
      sessionStorage.setItem('lockerhub-operation', JSON.stringify(active));
      operationDialog(active.openError || '');
    } else {
      const code = fields.get('code').trim().toUpperCase();
      if (!await stopCamera()) throw new Error(cameraMessage || 'Chưa giải phóng được webcam Pi.');
      showModal('<h2 id="modal-title">Đang chuẩn bị ngăn tủ…</h2><div class="transaction-busy"><span class="spinner"></span>Kiểm tra vận đơn và cảm biến</div><p class="modal-note">Vui lòng giữ nguyên trang cho đến khi có kết quả.</p>', true);
      active = await api('station/' + phase,{code});
      sessionStorage.setItem('lockerhub-operation',JSON.stringify(active));
      operationDialog(active.openError || '');
    }
  } catch (error) {
    errorNode.textContent = error.message;
    if (form.id === 'station-form' && !active) { modal.dataset.locked = 'false'; modal.close(); toast(error.message,true); }
    if (form.id === 'login-form') { await auth.logout(); user = null; data = {orders:[],slots:[],events:[]}; page = 'station'; render(); }
  } finally {
    if (form.id === 'station-account-form') form.elements.password.value = '';
    actionBusy = false; submit.disabled = false; submit.innerHTML = original;
    if (form.id === 'station-form' && !active) resetExpiredStationMode();
    if (user && ['login-form','register-form','admin-account-form','admin-order-form','admin-delete-form','admin-reconcile-form','admin-recover-form','admin-review-form'].includes(form.id) && !modal.open) navigate(form.id === 'login-form' ? 'overview' : page);
    if (form.id === 'station-form' && !active && phase === 'pickup') render();
  }
});

document.addEventListener('input', event => {
  if (event.target.id === 'order-search') { query = event.target.value; orderPage = 1; $('#table-region').innerHTML = tableRows(page === 'overview' && user?.role === 'admin'); }
});
modal.addEventListener('cancel', event => { if (modal.dataset.locked === 'true' || actionBusy) event.preventDefault(); });
window.addEventListener('hashchange', () => navigate(location.hash.slice(1)));
window.addEventListener('pagehide', () => { stopFaceDeviceCamera(); stopCamera(true); });
document.addEventListener('toggle', event => {
  if (event.target.id === 'station-diagnostics' && !event.target.open && stream) {
    void stopCamera().then(() => { if (page === 'station' && !actionBusy) render(); });
  }
}, true);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopCamera(true);
  else if (page === 'station' && !actionBusy) {
    const code = $('#station-code')?.value || '';
    render();
    if ($('#station-code')) $('#station-code').value = code;
  }
});

async function start() {
  $('#building-label').textContent = config.building;
  $('#locker-label').textContent = config.locker;
  $('#building-icon').innerHTML = icon('building');
  $('#today').textContent = new Intl.DateTimeFormat('vi-VN',{weekday:'short',day:'2-digit',month:'2-digit',year:'numeric'}).format(new Date());
  $('#footer-mode').textContent = modeLabel;
  try { await api('health'); setConnected(true); } catch { setConnected(false); }
  // Account identity is intentionally memory-only. Reload always returns to station.
  page = 'station'; history.replaceState(null,'','#station'); render();
  if (active) operationUncertainDialog('Đang khôi phục lượt giao nhận trên tab này.');
  setInterval(() => { if (page === 'station' && !document.hidden) pollDiagnostics(); }, 1000);
  setInterval(pollStationInput, 250);
  setInterval(() => { if (!document.hidden && page === 'system') void pollOtaStatus(); }, 3000);
  setInterval(() => {
    if (user?.role === 'admin' && ['overview','lockers'].includes(page) && !document.hidden) pollAdminLive();
  }, 1000);
  pollTimer = setInterval(async () => {
    if (document.hidden || actionBusy) return;
    if (user) await refreshData(true);
    else { try { await api('health'); setConnected(true); } catch { setConnected(false); } }
  },15000);
}
start();
