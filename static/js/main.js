// ─── THEME TOGGLE ─────────────────────────────────────────────────────────────

// ─── THEME TOGGLE ─────────────────────────────────────────────────────────────

function applyFlatpickrTheme(theme) {
  const link = document.getElementById('flatpickr-theme-css');
  if (link) {
    if (theme === 'dark') {
      link.href = "https://cdn.jsdelivr.net/npm/flatpickr/dist/themes/dark.css";
    } else {
      link.href = "https://cdn.jsdelivr.net/npm/flatpickr/dist/themes/light.css";
    }
  }
}

function toggleTheme() {
  const html = document.documentElement;
  const current = html.getAttribute('data-theme') || 'dark';
  const next = current === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  localStorage.setItem('theme', next);
  applyFlatpickrTheme(next);
}

// Apply saved theme immediately on page load
(function() {
  const saved = localStorage.getItem('theme') || 'dark';
  document.documentElement.setAttribute('data-theme', saved);
})();

// ─── MODAL HELPERS ────────────────────────────────────────────────────────────

function openModal(id) {
  document.getElementById(id).classList.add('active');
  document.body.style.overflow = 'hidden';
}

function closeModal(id) {
  document.getElementById(id).classList.remove('active');
  document.body.style.overflow = '';
}

// Close modal on overlay click
document.addEventListener('click', function(e) {
  if (e.target.classList.contains('modal-overlay')) {
    e.target.classList.remove('active');
    document.body.style.overflow = '';
  }
});

// Close on Escape
document.addEventListener('keydown', function(e) {
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay.active').forEach(m => {
      m.classList.remove('active');
    });
    document.body.style.overflow = '';
  }
});

// ─── SIDEBAR (MOBILE) ─────────────────────────────────────────────────────────

function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  sidebar.classList.toggle('open');
  overlay.classList.toggle('active');
}

function closeSidebar() {
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebarOverlay').classList.remove('active');
}

// ─── CHECKBOX TOGGLE ──────────────────────────────────────────────────────────

function toggleCheck(label) {
  const cb = label.querySelector('input[type="checkbox"]');
  cb.checked = !cb.checked;
  label.classList.toggle('checked', cb.checked);
}

// Initialize checkboxes on page load
// Initialize DOM
document.addEventListener('DOMContentLoaded', function() {
  // Apply flatpickr theme
  const savedTheme = localStorage.getItem('theme') || 'dark';
  applyFlatpickrTheme(savedTheme);

  // Initialize flatpickr on date inputs
  if (typeof flatpickr !== 'undefined') {
    flatpickr("input[type='date']", {
      locale: "ru",
      dateFormat: "Y-m-d",
      disableMobile: "true"
    });
  }

  // Checkboxes
  document.querySelectorAll('.checkbox-item input[type="checkbox"]').forEach(cb => {
    if (cb.checked) {
      cb.closest('.checkbox-item').classList.add('checked');
    }
  });

  // Auto-dismiss alerts after 5 seconds
  document.querySelectorAll('.alert').forEach(alert => {
    setTimeout(() => {
      alert.style.opacity = '0';
      alert.style.transform = 'translateX(10px)';
      alert.style.transition = 'all 0.3s ease';
      setTimeout(() => alert.remove(), 300);
    }, 5000);
  });
});
