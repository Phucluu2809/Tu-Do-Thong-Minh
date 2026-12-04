"""Static accessibility contracts for the buildless LockerHub frontend."""
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'dist' / 'index.html').read_text()
DESIGN = (ROOT / 'dist' / 'design.css').read_text()
APP = (ROOT / 'dist' / 'app.js').read_text()


def test_design_layer_is_loaded_after_legacy_styles():
    assert INDEX.index('/style.css') < INDEX.index('/design.css')
    assert 'design.css?v=' in INDEX
    assert 'app.js?v=' in INDEX


def test_station_menu_link_is_added_only_for_signed_in_admin():
    assert "if (role === 'admin') links.push(['station','scan']);" in APP


def test_topbar_uses_page_headings_instead_of_redundant_labels():
    assert 'id="breadcrumb"' not in INDEX
    assert "$('#breadcrumb')" not in APP
    assert 'id="top-logout"' in INDEX


def test_resident_account_routes_to_personal_details_and_existing_face_manager():
    assert "if (role === 'resident') links.push(['account','user']);" in APP
    assert "...(user?.role === 'resident' ? ['account'] : [])" in APP
    assert 'account: renderAccount' in APP
    account = APP.split('function renderAccount()', 1)[1].split('function orderPanel', 1)[0]
    assert all(field in account for field in ('user.name', 'user.email', 'user.apt'))
    assert 'data-action="face-profile"' in account
    assert "await api('face')" in account


def test_resident_overview_uses_full_width_orders_and_keeps_pickup_actions():
    view = APP.split('function renderResident()', 1)[1].split('function renderAccount()', 1)[0]
    assert 'resident-aside' not in view and 'resident-layout' not in view
    assert '+ orderPanel(false) + strip()' in view
    assert 'data-action="resident-pickup"' in view
    assert "main.dataset.role = user?.role || 'guest';" in APP
    assert 'main:is([data-page="overview"], [data-page="orders"])[data-role="resident"]' in DESIGN


def test_station_switches_between_responsive_scan_and_manual_methods():
    view = APP.split('function renderStation()', 1)[1].split('function diagnosticCamera(', 1)[0]
    for element in ('station-send-methods', 'station-scan-method', 'station-manual-method',
                    'station-face-workflow', 'station-face-method', 'pickup-otp-form'):
        assert element in view
    assert '.station-send-methods,' in DESIGN


def test_portrait_controls_live_in_face_dialog():
    account = APP.split('function renderAccount()', 1)[1].split('async function refreshAccountFace', 1)[0]
    dialog = APP.split('async function faceDialog(', 1)[1].split("document.addEventListener('change'", 1)[0]
    assert 'account-portrait' not in account
    assert 'portraitControls()' in dialog
    assert 'void refreshAccountPortrait()' in dialog


def test_scan_notices_use_the_shared_live_region_with_modal_open():
    assert 'id="toasts" class="toasts" role="status" aria-live="polite"' in INDEX
    assert 'modal.append(toasts);' in APP
    assert 'modalContent.innerHTML = html;' in APP
    assert 'const warning = active.openError || active.pickupWarnings?.[0];' in APP
    assert '${label} chưa hoàn tất. ${error.message}' in APP
    assert 'pointer-events: none;' in DESIGN.split('.toasts {', 1)[1].split('}', 1)[0]


def test_regular_interface_text_keeps_readable_minimum_size():
    assert 'font-size: 16px;' in DESIGN
    rem_sizes = [float(value) for value in re.findall(r'font-size:\s*([0-9.]+)rem', DESIGN)]
    assert rem_sizes
    assert min(rem_sizes) >= 0.75  # 12px metadata; normal labels are 14px or larger.
    assert '.nav-link {' in DESIGN and 'font-size: 0.9375rem;' in DESIGN
    assert '.btn {' in DESIGN and 'font-size: 0.875rem;' in DESIGN


def test_primary_dashboard_copy_is_concise():
    for obsolete in (
        'Một ngày vận hành thật nhẹ nhàng.',
        'Bốn ngăn tủ. Mọi thứ trong tầm mắt.',
        'Mỗi kiện hàng, một hành trình.',
        "icon('arrow')",
    ):
        assert obsolete not in APP
    assert 'Tổng quan hệ thống' in APP
    assert 'Quản lý ngăn tủ' in APP


def test_admin_cards_receive_live_status_and_recovery_requires_reopen():
    assert 'data-admin-slot-card=' in APP
    assert 'data-admin-slot-badge=' in APP
    assert "const view = adminSlotView(businessSlot, slot);" in APP
    assert 'Mở lại ngăn để xử lý' in APP
    assert 'Hãy bấm Mở lại ngăn, xử lý kiện hàng rồi mới đóng lại.' in APP
    assert 'if (complete) complete.disabled = true;' in APP
    assert 'const stateChanged = adminLiveData.slots.some' in APP
    assert 'refreshData().finally(() => { adminStateSync = false; });' in APP


def test_close_confirmation_copy_matches_deposit_and_pickup():
    assert "operationPhase === 'deposit'" in APP
    assert 'Đặt kiện xong, hãy xác nhận an toàn rồi bấm Hoàn tất & đóng cửa.' in APP
    assert 'Lấy kiện xong, hãy xác nhận an toàn rồi bấm Hoàn tất & đóng cửa.' in APP
    assert ': closeConfirmationPrompt(active.phase);' in APP


def test_admin_can_create_only_resident_accounts_in_production():
    assert 'data-action="admin-account-new"' in APP
    assert 'id="admin-account-form"' in APP
    assert "await api('admin/accounts'" in APP
    assert "user?.role === 'admin' && config.mode === 'production'" in APP
    assert 'autocomplete="new-password"' in APP
    assert 'name="role"' not in APP


def test_uncertain_pickup_result_never_leaves_the_web_spinner_locked():
    assert 'function operationUncertainDialog(message)' in APP
    assert 'data-action="operation-check"' in APP
    assert 'Kiểm tra lại trạng thái' in APP
    assert 'Không bấm đóng hoặc mở lại cho đến khi xác định được kết quả.' in APP
    assert "api('station/status', {ticket}, undefined, 5000)" in APP
    assert "undefined, 20000" in APP
    assert 'if (error.uncertain) operationUncertainDialog(error.message);' in APP
    assert "operationUncertain && result.status === 'opened'" in APP
