document.addEventListener('DOMContentLoaded', function () {
  if (window.lucide && window.lucide.createIcons) { window.lucide.createIcons(); }
  if (location.pathname === '/' || document.body.classList.contains('landing')) {
    document.body.classList.add('landing');
  }
  const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  const saved = localStorage.getItem('gsh-theme') || (prefersDark ? 'dark' : 'light');
  function setIcons(theme) {
    document.querySelectorAll('#toggleTheme i, .theme-toggle i').forEach(i => {
      i.setAttribute('data-lucide', theme === 'dark' ? 'moon' : 'sun');
    });
    if (window.lucide && window.lucide.createIcons) { window.lucide.createIcons(); }
  }
  function applyTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    localStorage.setItem('gsh-theme', t);
    setIcons(t);
    if (window.renderDashboardCharts) { window.renderDashboardCharts(); }
  }
  applyTheme(saved);
  const themeBtns = document.querySelectorAll('#toggleTheme, .theme-toggle');
  if (themeBtns.length) {
    themeBtns.forEach(btn => btn.addEventListener('click', () => {
      const current = document.documentElement.getAttribute('data-theme') || 'light';
      const next = current === 'light' ? 'dark' : 'light';
      applyTheme(next);
    }));
  }

  // Sidebar Toggle logic
  const sidebar = document.getElementById('gshSidebar');
  const sidebarToggleMobile = document.getElementById('sidebarToggleMobile');

  if (sidebar && sidebarToggleMobile) {
    sidebarToggleMobile.addEventListener('click', () => {
      sidebar.classList.toggle('show');
    });

    // Close sidebar when clicking outside on mobile
    document.addEventListener('click', (e) => {
      if (window.innerWidth <= 1024 && 
          !sidebar.contains(e.target) && 
          !sidebarToggleMobile.contains(e.target) && 
          sidebar.classList.contains('show')) {
        sidebar.classList.remove('show');
      }
    });
  }

  // System-wide Search Placeholder
  const topSearch = document.querySelector('.gsh-search input');
  if (topSearch) {
    topSearch.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') {
        const term = topSearch.value.trim();
        if (term) {
          alert(`Searching system for: "${term}"\n(Search feature is currently being indexed...)`);
        }
      }
    });
  }

  // Dark Mode Persistence & UI Refresh
  function updateThemeUI(theme) {
    const isDark = theme === 'dark';
    document.body.classList.toggle('dark-theme', isDark);
    if (window.lucide && window.lucide.createIcons) { window.lucide.createIcons(); }
  }
  const steps = document.querySelectorAll('.gsh-step');
  const panes = document.querySelectorAll('.gsh-step-pane');
  const nextBtn = document.getElementById('nextStep');
  const prevBtn = document.getElementById('prevStep');
  const submitBtn = document.getElementById('submitBtn');
  let currentStep = 1;
  function renderStep() {
    steps.forEach(s => s.classList.toggle('active', Number(s.dataset.step) === currentStep));
    panes.forEach(p => p.classList.toggle('active', Number(p.dataset.step) === currentStep));
    if (prevBtn) prevBtn.style.visibility = currentStep === 1 ? 'hidden' : 'visible';
    if (nextBtn) nextBtn.style.display = currentStep === 3 ? 'none' : 'inline-block';
    if (submitBtn) submitBtn.style.display = currentStep === 3 ? 'inline-block' : 'none';
  }
  if (nextBtn) nextBtn.addEventListener('click', () => { if (currentStep < 3) currentStep++; renderStep(); });
  if (prevBtn) prevBtn.addEventListener('click', () => { if (currentStep > 1) currentStep--; renderStep(); });
  if (steps.length && panes.length) renderStep();
  document.querySelectorAll('.gsh-dropzone').forEach(zone => {
    const inputId = zone.getAttribute('data-input');
    const input = inputId ? document.getElementById(inputId) : null;
    function openPicker() { if (input) input.click(); }
    zone.addEventListener('click', openPicker);
    zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('dragover'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
    zone.addEventListener('drop', e => {
      e.preventDefault();
      zone.classList.remove('dragover');
      if (input && e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        zone.querySelector('div').textContent = e.dataTransfer.files[0].name;
      }
    });
  });

  // Landing navbar scroll effect and hamburger
  const nav = document.querySelector('.landing-nav');
  if (nav) {
    let lastScroll = window.scrollY;
    window.addEventListener('scroll', () => {
      const y = window.scrollY;
      nav.style.boxShadow = y > 6 ? '0 8px 24px rgba(2,6,23,.08)' : 'none';
      lastScroll = y;
    });
    const toggler = document.querySelector('.landing-toggle');
    const links = document.querySelector('.landing-links');
    if (toggler && links) {
      toggler.addEventListener('click', () => links.classList.toggle('open'));
    }
  }

  // Ripple effect on buttons with .btn-ripple
  document.querySelectorAll('.btn-ripple').forEach(btn => {
    btn.addEventListener('click', (e) => {
      btn.classList.remove('rippling'); // reset
      const rect = btn.getBoundingClientRect();
      const spanX = e.clientX - rect.left;
      const spanY = e.clientY - rect.top;
      btn.style.setProperty('--ripple-x', `${spanX}px`);
      btn.style.setProperty('--ripple-y', `${spanY}px`);
      btn.classList.add('rippling');
      setTimeout(() => btn.classList.remove('rippling'), 500);
    });
  });

  // Scroll reveal
  const revealEls = document.querySelectorAll('.reveal');
  if (revealEls.length) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach(e => {
        if (e.isIntersecting) {
          e.target.classList.add('in-view');
          io.unobserve(e.target);
        }
      });
    }, { threshold: 0.12 });
    revealEls.forEach(el => io.observe(el));
  }

  // Animated counters
  const counterEls = document.querySelectorAll('[data-counter]');
  if (counterEls.length) {
    const animate = (el) => {
      const target = parseInt(el.getAttribute('data-counter') || '0', 10);
      const suffix = el.getAttribute('data-suffix') || '';
      let current = 0;
      const step = Math.max(1, Math.floor(target / 80));
      const tick = () => {
        current += step;
        if (current >= target) { el.textContent = target.toLocaleString() + suffix; return; }
        el.textContent = current.toLocaleString() + suffix;
        requestAnimationFrame(tick);
      };
      tick();
    };
    const io2 = new IntersectionObserver((entries) => {
      entries.forEach(e => {
        if (e.isIntersecting) {
          animate(e.target);
          io2.unobserve(e.target);
        }
      });
    }, { threshold: 0.2 });
    counterEls.forEach(el => io2.observe(el));
  }

  // Language toggle and accessibility
  const langBtns = document.querySelectorAll('[data-lang]');
  function applyLang(l) {
    localStorage.setItem('gsh-lang', l);
    document.documentElement.setAttribute('lang', l);
    const t = {
      en: {
        'hero.title': 'Smart Municipal Digital Services for Gaalkacyo',
        'hero.sub': 'Fast, secure and transparent public services that connect citizens, businesses and government in a modern digital hub.',
      },
      so: {
        'hero.title': 'Adeegyo Dijitaal oo Casri ah oo Gaalkacyo',
        'hero.sub': 'Adeegyo degdeg, ammaan ah oo hufan oo isku xira shacabka, ganacsiga iyo dowladda.',
      }
    };
    document.querySelectorAll('[data-i18n-key]').forEach(el => {
      const k = el.getAttribute('data-i18n-key');
      if (t[l] && t[l][k]) el.textContent = t[l][k];
    });
  }
  const savedLang = localStorage.getItem('gsh-lang') || 'en';
  applyLang(savedLang);
  if (langBtns.length) {
    langBtns.forEach(b => b.addEventListener('click', () => applyLang(b.getAttribute('data-lang'))));
  }
  const accBtn = document.querySelector('.accessibility-toggle');
  if (accBtn) {
    accBtn.addEventListener('click', () => {
      document.documentElement.classList.toggle('accessibility');
    });
  }

  // Prayer times placeholder
  const pr = { Fajr: '05:10', Dhuhr: '12:22', Maghrib: '18:15' };
  const prF = document.getElementById('prFajr');
  const prD = document.getElementById('prDhuhr');
  const prM = document.getElementById('prMaghrib');
  if (prF) prF.textContent = pr.Fajr;
  if (prD) prD.textContent = pr.Dhuhr;
  if (prM) prM.textContent = pr.Maghrib;

  // Mini charts
  function renderHomeMiniCharts() {
    if (!(window.Chart)) return;
    const l = document.getElementById('miniLine');
    const b = document.getElementById('miniBar');
    if (l) {
      new Chart(l.getContext('2d'), {
        type: 'line',
        data: { labels: ['Jan','Feb','Mar','Apr','May','Jun'], datasets: [{ data: [3,4,5,6,7,9], borderColor: '#3B82F6', tension: .35, fill: false }] },
        options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { display: false }, x: { display: false } }, elements: { point: { radius: 0 } } }
      });
    }
    if (b) {
      new Chart(b.getContext('2d'), {
        type: 'bar',
        data: { labels: ['A','B','C','D'], datasets: [{ data: [5,3,6,4], backgroundColor: '#10B981' }] },
        options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { display: false }, x: { display: false } } }
      });
    }
  }
  renderHomeMiniCharts();

  // Professional Phone Validation (Somalia +252) - Targeted & Inline Layout
  const phoneInputs = document.querySelectorAll('input[name*="phone"]');
  phoneInputs.forEach(input => {
    // Target ONLY phone fields and prevent double-wrapping
    if (!input.classList.contains('phone-field')) {
      input.classList.add('phone-field');
      input.setAttribute('placeholder', '9XXXXXXXX');
      input.setAttribute('maxlength', '9');
      
      const wrapper = document.createElement('div');
      wrapper.className = 'phone-wrapper';
      const codeSpan = document.createElement('span');
      codeSpan.className = 'country-code';
      codeSpan.textContent = '+252';
      
      input.parentNode.insertBefore(wrapper, input);
      wrapper.appendChild(codeSpan);
      wrapper.appendChild(input);
      
      const errorSpan = document.createElement('div');
      errorSpan.className = 'phone-error';
      errorSpan.textContent = 'Enter a valid Somali phone number (8–9 digits)';
      wrapper.parentNode.insertBefore(errorSpan, wrapper.nextSibling);
    }

    input.addEventListener('input', function() {
      // Remove non-numbers
      this.value = this.value.replace(/[^0-9]/g, '');
      // Limit to 9 digits
      if (this.value.length > 9) {
        this.value = this.value.slice(0, 9);
      }
      
      // Real-time validation for error message
      const error = this.parentElement.nextElementSibling;
      if (error && error.classList.contains('phone-error')) {
        if (this.value.length > 0 && (this.value.length < 8 || this.value.length > 9)) {
          error.style.display = 'block';
        } else {
          error.style.display = 'none';
        }
      }
    });

    input.addEventListener('blur', function() {
      const error = this.parentElement.nextElementSibling;
      if (this.value.length > 0 && this.value.length < 8) {
        if (error && error.classList.contains('phone-error')) {
          error.style.display = 'block';
        }
      }
    });
  });

  // Form submission handling to include +252
  document.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', function(e) {
      const phones = form.querySelectorAll('input[name*="phone"]');
      let valid = true;
      phones.forEach(p => {
        if (p.value.length > 0 && (p.value.length < 8 || p.value.length > 9)) {
          valid = false;
          const error = p.parentElement.nextElementSibling;
          if (error && error.classList.contains('phone-error')) {
            error.style.display = 'block';
          }
        }
      });
      
      if (!valid) {
        e.preventDefault();
        alert("Please enter a valid Somali phone number (8-9 digits).");
      }
    });
  });
});

