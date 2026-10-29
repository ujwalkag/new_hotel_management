/* ============================================
   Hotel Management System — Core JavaScript
   ============================================ */
(function () {
    'use strict';

    /* ------------------------------------------------
       CSRF Token
    ------------------------------------------------ */
    function getCsrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        if (meta) return meta.getAttribute('content');
        var cookies = document.cookie.split(';');
        for (var i = 0; i < cookies.length; i++) {
            var c = cookies[i].trim();
            if (c.indexOf('csrftoken=') === 0) return c.substring('csrftoken='.length);
        }
        return '';
    }

    /* ------------------------------------------------
       Language Helpers
    ------------------------------------------------ */
    function getCurrentLang() {
        return document.body.getAttribute('data-lang') || 'hi';
    }

    function setLangUI(lang) {
        document.body.setAttribute('data-lang', lang);
        document.documentElement.lang = lang;
        document.querySelectorAll('.lang-toggle button').forEach(function (btn) {
            btn.classList.toggle('active', btn.getAttribute('data-lang') === lang);
            btn.setAttribute('aria-pressed', btn.getAttribute('data-lang') === lang ? 'true' : 'false');
        });
    }

    function switchLanguage(lang) {
        if (lang === getCurrentLang()) return Promise.resolve();
        if (!window.confirm(gettext('Changing language reloads this screen. Unsaved changes will be lost. Continue?'))) {
            return Promise.resolve();
        }
        return apiCall('/api/set-language/', 'POST', { language: lang })
            .then(function () { window.location.reload(); })
            .catch(function (err) { showToast(gettext('Language change failed: ') + err.message, 'error'); });
    }

    function getLocalizedName(item, lang) {
        lang = lang || getCurrentLang();
        if (lang === 'hi' && item.name_hi) return item.name_hi;
        return item.name_en || item.name || '';
    }

    /* ------------------------------------------------
       API Helper (fetch wrapper)
    ------------------------------------------------ */
    function apiCall(url, method, data) {
        method = method || 'GET';
        var opts = {
            method: method,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            credentials: 'same-origin'
        };

        if (data && method === 'GET') {
            var params = new URLSearchParams();
            Object.keys(data).forEach(function (k) {
                if (data[k] !== null && data[k] !== undefined && data[k] !== '') {
                    params.append(k, data[k]);
                }
            });
            var qs = params.toString();
            if (qs) url += (url.indexOf('?') !== -1 ? '&' : '?') + qs;
        } else if (data && method !== 'GET') {
            opts.body = JSON.stringify(data);
        }

        return fetch(url, opts).then(function (resp) {
            if (!resp.ok) {
                var errorType = resp.headers.get('content-type') || '';
                if (errorType.indexOf('application/json') !== -1) {
                    return resp.json().then(function (body) { throw new Error(body.error || 'HTTP ' + resp.status); });
                }
                throw new Error(interpolate(gettext('HTTP %(status)s. Please refresh or sign in again.'), {status: resp.status}, true));
            }
            var ct = resp.headers.get('content-type') || '';
            return ct.indexOf('application/json') !== -1 ? resp.json() : resp.text();
        });
    }

    /* ------------------------------------------------
       Toast Notification System
    ------------------------------------------------ */
    var TOAST_ICONS = {
        success: '✓',
        error: '✗',
        warning: '⚠',
        info: 'ℹ'
    };

    function getToastContainer() {
        var el = document.getElementById('toast-container');
        if (!el) {
            el = document.createElement('div');
            el.id = 'toast-container';
            el.className = 'toast-container';
            document.body.appendChild(el);
        }
        return el;
    }

    function showToast(message, type, duration) {
        type = type || 'info';
        duration = duration !== undefined ? duration : 4000;
        var container = getToastContainer();
        var toast = document.createElement('div');
        toast.className = 'toast ' + type;
        toast.innerHTML =
            '<span class="toast-icon">' + (TOAST_ICONS[type] || 'ℹ') + '</span>' +
            '<span class="toast-msg">' + escapeHtml(message) + '</span>' +
            '<button class="toast-close">&times;</button>';
        toast.querySelector('.toast-close').addEventListener('click', function () {
            removeToast(toast);
        });
        container.appendChild(toast);
        if (duration > 0) {
            setTimeout(function () { removeToast(toast); }, duration);
        }
        return toast;
    }

    function removeToast(toast) {
        if (!toast || !toast.parentNode) return;
        toast.classList.add('toast-exit');
        setTimeout(function () { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 300);
    }

    /* ------------------------------------------------
       Modal System
    ------------------------------------------------ */
    function openModal(modalId) {
        var overlay = document.getElementById(modalId);
        if (!overlay) return;
        overlay.classList.add('active');
        document.body.style.overflow = 'hidden';

        function onOverlayClick(e) {
            if (e.target === overlay) { closeModal(modalId); }
        }
        function onEsc(e) {
            if (e.key === 'Escape') { closeModal(modalId); document.removeEventListener('keydown', onEsc); }
        }
        overlay.addEventListener('click', onOverlayClick);
        document.addEventListener('keydown', onEsc);
        overlay._cleanModal = function () {
            overlay.removeEventListener('click', onOverlayClick);
            document.removeEventListener('keydown', onEsc);
        };
    }

    function closeModal(modalId) {
        var overlay = document.getElementById(modalId);
        if (!overlay) return;
        overlay.classList.remove('active');
        document.body.style.overflow = '';
        if (overlay._cleanModal) { overlay._cleanModal(); overlay._cleanModal = null; }
    }

    /* ------------------------------------------------
       Number / Currency Formatting
    ------------------------------------------------ */
    function formatCurrency(amount) {
        var num = parseFloat(amount) || 0;
        return '₹' + num.toLocaleString(getCurrentLang() === 'hi' ? 'hi-IN' : 'en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function formatNumber(num) {
        return parseFloat(num || 0).toLocaleString(getCurrentLang() === 'hi' ? 'hi-IN' : 'en-IN');
    }

    /* ------------------------------------------------
       Date / Time Helpers
    ------------------------------------------------ */
    function formatDateTime(dateStr) {
        if (!dateStr) return '';
        var d = new Date(dateStr);
        var locale = getCurrentLang() === 'hi' ? 'hi-IN' : 'en-IN';
        return d.toLocaleDateString(locale, { day: '2-digit', month: 'short', year: 'numeric' }) +
            ' ' + d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit', hour12: true });
    }

    function formatDate(dateStr) {
        if (!dateStr) return '';
        return new Date(dateStr).toLocaleDateString(getCurrentLang() === 'hi' ? 'hi-IN' : 'en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
    }

    function formatTime(dateStr) {
        if (!dateStr) return '';
        return new Date(dateStr).toLocaleTimeString(getCurrentLang() === 'hi' ? 'hi-IN' : 'en-IN', { hour: '2-digit', minute: '2-digit', hour12: true });
    }

    function timeAgo(dateStr) {
        if (!dateStr) return '';
        var now = Date.now();
        var then = new Date(dateStr).getTime();
        var diff = Math.floor((now - then) / 60000);
        if (diff < 1) return gettext('Just now');
        if (diff < 60) return diff + gettext('m');
        var h = Math.floor(diff / 60);
        if (h < 24) return h + gettext('h') + ' ' + (diff % 60) + gettext('m');
        return formatDateTime(dateStr);
    }

    /* ------------------------------------------------
       Print Receipt Helper
    ------------------------------------------------ */
    function printReceipt(billId) {
        var url = '/billing/receipt/' + billId + '/';
        var w = window.open(url, '_blank', 'width=360,height=650,scrollbars=yes,menubar=no,toolbar=no');
        if (!w) {
            showToast(gettext('Pop-up blocked. Please allow pop-ups for printing.'), 'warning');
        }
    }

    /* ------------------------------------------------
       Utility Functions
    ------------------------------------------------ */
    function escapeHtml(str) {
        var div = document.createElement('div');
        div.textContent = str || '';
        return div.innerHTML;
    }

    function debounce(fn, delay) {
        var timer;
        delay = delay || 300;
        return function () {
            var ctx = this, args = arguments;
            clearTimeout(timer);
            timer = setTimeout(function () { fn.apply(ctx, args); }, delay);
        };
    }

    function throttle(fn, limit) {
        var last = 0;
        return function () {
            var now = Date.now();
            if (now - last >= limit) {
                last = now;
                fn.apply(this, arguments);
            }
        };
    }

    /* ------------------------------------------------
       Confirm Dialog
    ------------------------------------------------ */
    function confirmAction(message, onConfirm, onCancel) {
        var id = 'confirm-' + Date.now();
        var overlay = document.createElement('div');
        overlay.id = id;
        overlay.className = 'modal-overlay active';
        overlay.innerHTML =
            '<div class="modal" style="max-width:400px">' +
              '<div class="modal-header">' +
                '<h3><span class="lang-en">Confirm</span><span class="lang-hi">पुष्टि करें</span></h3>' +
                '<button class="modal-close" data-action="cancel">&times;</button>' +
              '</div>' +
              '<div class="modal-body"><p>' + escapeHtml(message) + '</p></div>' +
              '<div class="modal-footer">' +
                '<button class="btn btn-outline" data-action="cancel">' +
                  gettext('Cancel') +
                '</button>' +
                '<button class="btn btn-danger" data-action="confirm">' +
                  '<span class="lang-en">Confirm</span><span class="lang-hi">पुष्टि करें</span>' +
                '</button>' +
              '</div>' +
            '</div>';
        document.body.appendChild(overlay);

        overlay.addEventListener('click', function (e) {
            var action = e.target.getAttribute('data-action') || (e.target.closest('[data-action]') || {}).getAttribute && e.target.closest('[data-action]') && e.target.closest('[data-action]').getAttribute('data-action');
            if (action === 'confirm') {
                overlay.remove();
                if (typeof onConfirm === 'function') onConfirm();
            } else if (action === 'cancel' || e.target === overlay) {
                overlay.remove();
                if (typeof onCancel === 'function') onCancel();
            }
        });
    }

    /* ------------------------------------------------
       Beep Sound (Kitchen Notifications)
    ------------------------------------------------ */
    function playBeep(freq, duration) {
        try {
            var ctx = new (window.AudioContext || window.webkitAudioContext)();
            var osc = ctx.createOscillator();
            var gain = ctx.createGain();
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.frequency.value = freq || 800;
            osc.type = 'sine';
            gain.gain.value = 0.3;
            osc.start();
            setTimeout(function () { osc.stop(); ctx.close(); }, duration || 200);
        } catch (e) { /* Audio API not supported */ }
    }

    /* ------------------------------------------------
       Table Sorting Helper
    ------------------------------------------------ */
    function sortTable(tableEl, colIdx, type) {
        var tbody = tableEl.querySelector('tbody');
        if (!tbody) return;
        var rows = Array.from(tbody.rows);
        var asc = tableEl.getAttribute('data-sort-asc') !== 'true';
        tableEl.setAttribute('data-sort-asc', asc);

        rows.sort(function (a, b) {
            var va = (a.cells[colIdx] || {}).textContent || '';
            var vb = (b.cells[colIdx] || {}).textContent || '';
            if (type === 'number') {
                va = parseFloat(va.replace(/[^\d.-]/g, '')) || 0;
                vb = parseFloat(vb.replace(/[^\d.-]/g, '')) || 0;
            } else {
                va = va.trim().toLowerCase();
                vb = vb.trim().toLowerCase();
            }
            if (va < vb) return asc ? -1 : 1;
            if (va > vb) return asc ? 1 : -1;
            return 0;
        });

        rows.forEach(function (r) { tbody.appendChild(r); });
    }

    /* ------------------------------------------------
       Sidebar Init
    ------------------------------------------------ */
    function initSidebar() {
        // Highlight active nav item
        var path = window.location.pathname;
        document.querySelectorAll('.sidebar .nav-item[href]').forEach(function (item) {
            var href = item.getAttribute('href');
            if (href && href !== '/' && path.indexOf(href) === 0) {
                item.classList.add('active');
            } else if (href === '/' && path === '/') {
                item.classList.add('active');
            }
        });

        // Mobile toggle
        var toggleBtn = document.querySelector('.sidebar-toggle');
        var sidebar = document.querySelector('.sidebar');
        var backdrop = document.querySelector('.sidebar-backdrop');
        if (toggleBtn && sidebar) {
            toggleBtn.addEventListener('click', function () {
                sidebar.classList.toggle('open');
                if (backdrop) backdrop.classList.toggle('open');
            });
            if (backdrop) {
                backdrop.addEventListener('click', function () {
                    sidebar.classList.remove('open');
                    backdrop.classList.remove('open');
                });
            }
            // Close sidebar on nav click (mobile)
            sidebar.querySelectorAll('.nav-item[href]').forEach(function (item) {
                item.addEventListener('click', function () {
                    if (window.innerWidth <= 768) {
                        sidebar.classList.remove('open');
                        if (backdrop) backdrop.classList.remove('open');
                    }
                });
            });
        }

        // Language toggle buttons
        document.querySelectorAll('.lang-toggle button').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var lang = btn.getAttribute('data-lang');
                if (lang) switchLanguage(lang);
            });
        });

        setLangUI(getCurrentLang());
        var billLanguage = document.getElementById('bill-language');
        if (billLanguage) billLanguage.value = getCurrentLang();
        ['checkout-language', 'detail-bill-lang'].forEach(function (id) {
            var select = document.getElementById(id);
            if (select) select.value = getCurrentLang();
        });
    }

    /* ------------------------------------------------
       Generic Tab Switcher
    ------------------------------------------------ */
    function initTabs(containerSelector) {
        var container = document.querySelector(containerSelector);
        if (!container) return;
        var buttons = container.querySelectorAll('.tab-btn');
        buttons.forEach(function (btn) {
            btn.addEventListener('click', function () {
                var target = btn.getAttribute('data-tab');
                // Deactivate all
                buttons.forEach(function (b) { b.classList.remove('active'); });
                container.parentElement.querySelectorAll('.tab-content').forEach(function (tc) { tc.classList.remove('active'); });
                // Activate clicked
                btn.classList.add('active');
                var tabEl = document.getElementById(target);
                if (tabEl) tabEl.classList.add('active');
            });
        });
    }

    /* ------------------------------------------------
       Form Validation Helpers
    ------------------------------------------------ */
    function validateRequired(input) {
        var val = (input.value || '').trim();
        if (!val) {
            input.classList.add('error');
            input.classList.remove('valid');
            return false;
        }
        input.classList.remove('error');
        input.classList.add('valid');
        return true;
    }

    function clearValidation(input) {
        input.classList.remove('error', 'valid');
    }

    /* ------------------------------------------------
       DOMContentLoaded
    ------------------------------------------------ */
    document.addEventListener('DOMContentLoaded', function () {
        initSidebar();
    });

    /* ------------------------------------------------
       Public API
    ------------------------------------------------ */
    window.Hotel = {
        getCsrfToken: getCsrfToken,
        getCurrentLang: getCurrentLang,
        switchLanguage: switchLanguage,
        getLocalizedName: getLocalizedName,
        apiCall: apiCall,
        showToast: showToast,
        openModal: openModal,
        closeModal: closeModal,
        formatCurrency: formatCurrency,
        formatNumber: formatNumber,
        formatDateTime: formatDateTime,
        formatDate: formatDate,
        formatTime: formatTime,
        timeAgo: timeAgo,
        printReceipt: printReceipt,
        escapeHtml: escapeHtml,
        debounce: debounce,
        throttle: throttle,
        confirmAction: confirmAction,
        playBeep: playBeep,
        sortTable: sortTable,
        initTabs: initTabs,
        validateRequired: validateRequired,
        clearValidation: clearValidation
    };

})();
