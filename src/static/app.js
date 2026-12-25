/**
 * Smart Entertainment Recommender - Application Client Script
 * Controls Page Routing, API Integration, Carousel, and Modal Popups
 * Supports dual-mode execution: Live API backend & Static GitHub Pages fallback.
 */

document.addEventListener('DOMContentLoaded', () => {
  // DOM Elements
  const landingPage = document.getElementById('landing-page');
  const dashboardPage = document.getElementById('dashboard-page');
  const btnGetStarted = document.getElementById('btn-get-started');
  const btnHeroSearch = document.getElementById('btn-hero-search');
  const btnHomeNav = document.getElementById('btn-home-nav');
  const btnBackLanding = document.getElementById('btn-back-landing');

  const selectTitleSearch = document.getElementById('select-title-search');
  const selectSource = document.getElementById('select-source');
  const selectGenre = document.getElementById('select-genre');
  const selectRating = document.getElementById('select-rating');
  const selectLanguage = document.getElementById('select-language');
  const inputTopN = document.getElementById('input-top-n');
  const btnRunRec = document.getElementById('btn-run-recommendation');
  const platformTabs = document.querySelectorAll('.platform-tab');
  const cardsGrid = document.getElementById('recommendation-cards-grid');
  const queryHeading = document.getElementById('query-movie-heading');

  const modal = document.getElementById('movie-detail-modal');
  const btnCloseModal = document.getElementById('btn-close-modal');

  let allTitlesList = [];
  let catalogData = [];
  let cutoff;
  let scoreDenominator;
  let recentDetailMinScore;
  let catalogFieldRanges = {};
  let staticMode = false;
  let currentSourceFilter = 'all';

  const API_BASE = '/api';
  const images = 'https://image.tmdb.org/t/p/';
  const hero = document.querySelector('.hero-section');
  const controls = hero.querySelector('.hero-controls');
  const pause = document.getElementById('hero-pause');
  const info = document.getElementById('hero-info');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let slides = [];
  let current = 0;
  let timer;
  let paused = reduced.matches;
  let pool = [];
  let lineupDate;

  function setPoster(img, item, sizes) {
    const original = item.poster_url || '';
    const path = item.poster_path || (original.startsWith(images) && original.slice(original.lastIndexOf('/')));
    // Keep the original thumbnail as the last retry for IMDb-hosted posters.
    const imdb = original.startsWith('https://m.media-amazon.com/images/M/')
      ? original.replace(/\._V1_[^/]+\.jpg$/, '._V1_UX500_.jpg') : '';
    img.removeAttribute('srcset');
    img.style.visibility = 'hidden';
    img.onload = () => { img.style.visibility = 'visible'; };
    img.onerror = () => {
      img.style.visibility = 'hidden';
      img.onerror = null;
      img.removeAttribute('srcset');
      if (original.startsWith('https://') && (item.poster_path || (imdb && imdb !== original))) {
        img.src = original;
      }
    };
    if (path && /^\/[\w-]+\.(jpg|png|webp)$/.test(path)) {
      img.sizes = sizes;
      img.srcset = [342, 500, 780].map(w => images + 'w' + w + path + ' ' + w + 'w').join(', ');
      img.src = images + 'w500' + path;
    } else if (original.startsWith('https://')) {
      img.src = imdb || original;
    } else {
      img.removeAttribute('src');
    }
  }

  // PAGE NAVIGATION ROUTER
  // --------------------------------------------------------------------------
  function navigateTo(pageId) {
    if (pageId === 'dashboard') {
      landingPage.classList.remove('active');
      dashboardPage.classList.add('active');
      window.scrollTo(0, 0);
      loadDashboardData();
    } else {
      dashboardPage.classList.remove('active');
      landingPage.classList.add('active');
      window.scrollTo(0, 0);
      refreshLineup();
    }
    schedule();
  }

  btnGetStarted.addEventListener('click', () => navigateTo('dashboard'));
  btnHeroSearch.addEventListener('click', () => {
    if (slides.length) browseSimilar(slides[current].film.title);
    else navigateTo('dashboard');
  });
  btnHomeNav.addEventListener('click', (e) => {
    e.preventDefault();
    navigateTo('landing');
  });
  btnBackLanding.addEventListener('click', (e) => {
    e.preventDefault();
    navigateTo('landing');
  });

  if (window.location.hash === '#dashboard') {
    navigateTo('dashboard');
  }

  document.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const targetId = link.getAttribute('href').replace('#', '');
      const targetEl = document.getElementById(targetId);
      if (targetEl) {
        targetEl.scrollIntoView();
      }
    });
  });

  // --------------------------------------------------------------------------
  function browseSimilar(title) {
    selectTitleSearch.value = title;
    selectGenre.value = selectLanguage.value = selectRating.value = 'all';
    suggestionsBox.classList.add('hidden');
    currentSourceFilter = selectSource.value = 'all';
    updatePlatformTabsActiveUI();
    navigateTo('dashboard');
  }

  const nav = document.querySelector('.navbar');
  window.addEventListener('scroll', () => nav.classList.toggle('solid', scrollY > 45), { passive: true });

  function schedule() {
    clearTimeout(timer);
    if (paused || slides.length < 2 || document.hidden || modal.open ||
        !landingPage.classList.contains('active') || hero.matches(':focus-within') ||
        (matchMedia('(hover:hover)').matches && hero.matches(':hover'))) return;
    timer = setTimeout(() => showSlide(current + 1), 8000);
  }

  function showSlide(index) {
    current = (index + slides.length) % slides.length;
    const { film, img } = slides[current];
    const art = hero.querySelector('.hero-art');
    const previous = art.firstElementChild;
    art.append(img);
    if (previous && previous !== img) {
      setTimeout(() => { if (art.lastElementChild !== previous) previous.remove(); }, 700);
    }
    const title = hero.querySelector('h1');
    title.textContent = film.name;
    title.classList.toggle('long', film.name.length > 24);
    const duration = Math.floor(film.duration / 60) + 'h ' + film.duration % 60 + 'm';
    const tags = ['★ ' + film.rating.toFixed(1), film.year, duration, film.genre];
    hero.querySelector('.hero-meta').replaceChildren(...tags.map(text => {
      const span = document.createElement('span');
      span.textContent = text;
      return span;
    }));
    hero.querySelector('.hero-subtext').textContent = film.overview;
    btnHeroSearch.querySelector('span').textContent = 'Find similar';
    info.hidden = false;
    updateControls();
  }

  function updateControls() {
    controls.hidden = slides.length < 2;
    document.getElementById('hero-count').textContent = (current + 1) + ' / ' + slides.length;
    pause.setAttribute('aria-label', paused ? 'Play slideshow' : 'Pause slideshow');
    pause.querySelector('path').setAttribute('d', paused ? 'M7 4v16l13-8z' : 'M9 5v14M15 5v14');
    schedule();
  }

  pause.addEventListener('click', () => {
    paused = !paused;
    updateControls();
  });
  reduced.addEventListener('change', () => {
    paused = reduced.matches;
    updateControls();
  });
  document.getElementById('hero-next').addEventListener('click', () => showSlide(current + 1));
  document.getElementById('hero-prev').addEventListener('click', () => showSlide(current - 1));
  info.addEventListener('click', () => openModal(slides[current].film));
  for (const event of ['mouseenter', 'mouseleave', 'focusin', 'focusout']) {
    hero.addEventListener(event, () => setTimeout(schedule, 0));
  }
  modal.addEventListener('close', schedule);
  document.addEventListener('visibilitychange', schedule);

  async function refreshLineup() {
    const day = Math.floor(Date.now() / 86400000);
    if (!pool.length || day === lineupDate || !landingPage.classList.contains('active')) return;
    lineupDate = day;
    const loaded = [];
    for (const film of dailyFilms(pool, day)) {
      const img = new Image();
      img.alt = '';
      img.fetchPriority = loaded.length ? 'low' : 'high';
      const width = innerWidth * devicePixelRatio;
      const size = width > 1600 ? 'original' : width > 780 ? 'w1280' : 'w780';
      const ready = await new Promise(resolve => {
        const timeout = setTimeout(() => resolve(false), 6500);
        img.onload = img.onerror = () => {
          clearTimeout(timeout);
          resolve(img.naturalWidth >= Math.min(780, innerWidth) && img.naturalWidth > img.naturalHeight);
        };
        img.src = images + size + film.backdrop;
      });
      if (day !== lineupDate) return;
      if (!ready) continue;
      loaded.push({ film, img });
      if (loaded.length === 1) {
        slides = loaded;
        showSlide(0);
      } else {
        updateControls();
      }
      if (loaded.length === 5) break;
    }
    if (!loaded.length) {
      lineupDate = undefined;
      slides = [];
      clearTimeout(timer);
      controls.hidden = info.hidden = true;
      hero.querySelector('.hero-art').replaceChildren();
      hero.querySelector('h1').textContent = 'What should you watch next?';
      hero.querySelector('.hero-meta').replaceChildren();
      hero.querySelector('.hero-subtext').textContent = 'Choose a film or series to find similar titles across Netflix, IMDb and TMDB.';
      btnHeroSearch.querySelector('span').textContent = 'Browse titles';
    }
  }

  function renderShelf(label, items) {
    const shelf = document.getElementById('shelf').content.firstElementChild.cloneNode(true);
    shelf.querySelector('h2').textContent = label;
    const track = shelf.querySelector('.carousel-track');
    shelf.querySelectorAll('button').forEach((button, index) => {
      button.setAttribute('aria-label', (index ? 'Next ' : 'Previous ') + label);
      button.addEventListener('click', () => track.scrollBy({ left: (index ? 1 : -1) * track.clientWidth * .85 }));
    });
    for (const [index, item] of items.entries()) {
      const card = document.createElement('button');
      card.className = 'trend-card';
      card.innerHTML = '<span class="rank" aria-hidden="true"></span>' +
        '<img class="trend-poster" alt="" loading="lazy">' +
        '<span class="trend-overlay"><strong class="trend-title"></strong>' +
        '<span class="trend-platforms"></span></span>';
      card.querySelector('.rank').textContent = String(index + 1).padStart(2, '0');
      card.querySelector('.trend-title').textContent = item.title;
      const meta = card.querySelector('.trend-platforms');
      meta.textContent = item.source === 'imdb' ? 'IMDb' : item.source === 'tmdb' ? 'TMDB' : 'Netflix';
      if (item.rating) {
        const rating = document.createElement('span');
        rating.className = 'platform-badge';
        rating.textContent = '★ ' + item.rating.toFixed(1);
        meta.append(rating);
      }
      setPoster(card.querySelector('img'), item, '(max-width:620px) 42vw, (max-width:1200px) 22vw, 190px');
      card.addEventListener('click', () => browseSimilar(item.title));
      track.append(card);
    }
    document.getElementById('top-rated').append(shelf);
  }

  async function loadHome() {
    for (const url of ['/api/home', 'data/home.json']) {
      try {
        const response = await fetch(url);
        if (!response.ok) continue;
        const home = await response.json();
        pool = home.featured;
        refreshLineup();
        Object.entries(home.collections).forEach(([label, items]) => renderShelf(label, items));
        return;
      } catch (error) {
        console.warn('Could not load home data', error);
      }
    }
    document.getElementById('top-rated').textContent = 'Collections unavailable. Try Browse titles.';
  }
  loadHome();

  // DASHBOARD DATA & METADATA
  // --------------------------------------------------------------------------
  async function loadDashboardData() {
    if (allTitlesList.length === 0) {
      try {
        const res = await fetch(`${API_BASE}/meta`);
        if (res.ok) {
          const json = await res.json();
          if (json.status === 'success') {
            allTitlesList = json.titles || [];
            populateTitleDropdown(allTitlesList);
            populateGenreDropdown(json.genres || []);
            populateLanguageDropdown(json.languages || []);
          }
        } else {
          throw new Error('Use static meta fallback');
        }
      } catch (err) {
        staticMode = true;
        try {
          const resMeta = await fetch('data/meta.json');
          const jsonMeta = await resMeta.json();
          allTitlesList = jsonMeta.titles || [];
          populateTitleDropdown(allTitlesList);
          populateGenreDropdown(jsonMeta.genres || []);
          populateLanguageDropdown(jsonMeta.languages || []);

        } catch (e) {
          console.error('Failed to load static meta:', e);
        }
      }
    }
    if (staticMode) {
      cardsGrid.innerHTML = '<div style="grid-column:1/-1; text-align:center; padding:2rem; color:var(--text-muted);">Choose a title or filter, then run a search to load recommendations.</div>';
      return;
    }
    fetchRecommendations();
  }

  const suggestionsBox = document.getElementById('autocomplete-suggestions');
  let selectedSuggestionIndex = -1;

  function renderSuggestions(query) {
    if (!suggestionsBox) return;
    const cleanQuery = query.trim().toLowerCase();

    if (!cleanQuery) {
      suggestionsBox.classList.add('hidden');
      suggestionsBox.innerHTML = '';
      selectedSuggestionIndex = -1;
      return;
    }

    const startsWithMatches = [];
    const includesMatches = [];

    for (let i = 0; i < allTitlesList.length; i++) {
      const t = allTitlesList[i];
      const tLower = t.toLowerCase();
      if (tLower.startsWith(cleanQuery)) {
        startsWithMatches.push(t);
        if (startsWithMatches.length >= 35) break;
      } else if (tLower.includes(cleanQuery)) {
        if (startsWithMatches.length + includesMatches.length < 50) {
          includesMatches.push(t);
        }
      }
    }

    const matches = [...startsWithMatches, ...includesMatches].slice(0, 40);

    if (matches.length === 0) {
      suggestionsBox.textContent = "No matching movies";
      suggestionsBox.classList.remove('hidden');
      selectedSuggestionIndex = -1;
      return;
    }

    suggestionsBox.innerHTML = '';
    selectedSuggestionIndex = -1;

    matches.forEach((itemTitle, idx) => {
      const div = document.createElement('div');
      div.className = 'autocomplete-item';
      div.dataset.index = idx;
      div.dataset.title = itemTitle;
      div.textContent = itemTitle;

      div.addEventListener('mousedown', (e) => {
        e.preventDefault();
        selectTitleSearch.value = itemTitle;
        selectGenre.value = 'all';
        suggestionsBox.classList.add('hidden');
        fetchRecommendations();
      });

      suggestionsBox.appendChild(div);
    });

    suggestionsBox.classList.remove('hidden');
  }

  function populateTitleDropdown(titles) {
    allTitlesList = titles || [];
    if (!selectTitleSearch.value) {
      selectTitleSearch.value = "The Godfather";
    }
  }

  function populateGenreDropdown(genres) {
    selectGenre.innerHTML = '<option value="all">All</option>';
    genres.forEach(g => {
      const opt = document.createElement('option');
      opt.value = g;
      opt.textContent = g.charAt(0).toUpperCase() + g.slice(1);
      selectGenre.appendChild(opt);
    });
  }

  function populateLanguageDropdown(languages) {
    selectLanguage.innerHTML = '<option value="all">All</option>';
    languages.forEach(l => {
      const opt = document.createElement('option');
      opt.value = l;
      opt.textContent = l.charAt(0).toUpperCase() + l.slice(1);
      selectLanguage.appendChild(opt);
    });
  }

  // Interlocking Dropdowns
  selectGenre.addEventListener('change', () => {
    if (selectGenre.value !== 'all') {
      selectTitleSearch.value = '';
      if (suggestionsBox) suggestionsBox.classList.add('hidden');
    }
    fetchRecommendations();
  });

  selectTitleSearch.addEventListener('input', (e) => {
    const val = e.target.value;
    if (val.trim() !== '') {
      selectGenre.value = 'all';
    }
    renderSuggestions(val);
    fetchRecommendations();
  });

  selectTitleSearch.addEventListener('focus', () => {
    if (selectTitleSearch.value.trim() !== '') {
      renderSuggestions(selectTitleSearch.value);
    }
  });

  selectTitleSearch.addEventListener('blur', () => {
    setTimeout(() => {
      if (suggestionsBox) suggestionsBox.classList.add('hidden');
    }, 200);
  });

  selectTitleSearch.addEventListener('keydown', (e) => {
    if (!suggestionsBox || suggestionsBox.classList.contains('hidden')) return;
    const items = suggestionsBox.querySelectorAll('.autocomplete-item');
    if (items.length === 0) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      selectedSuggestionIndex = (selectedSuggestionIndex + 1) % items.length;
      updateActiveSuggestion(items);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      selectedSuggestionIndex = (selectedSuggestionIndex - 1 + items.length) % items.length;
      updateActiveSuggestion(items);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (selectedSuggestionIndex >= 0 && items[selectedSuggestionIndex]) {
        const title = items[selectedSuggestionIndex].dataset.title;
        selectTitleSearch.value = title;
        selectGenre.value = 'all';
        suggestionsBox.classList.add('hidden');
        fetchRecommendations();
      }
    } else if (e.key === 'Escape') {
      suggestionsBox.classList.add('hidden');
    }
  });

  function updateActiveSuggestion(items) {
    items.forEach((item, idx) => {
      if (idx === selectedSuggestionIndex) {
        item.classList.add('active');
        item.scrollIntoView({ block: 'nearest' });
      } else {
        item.classList.remove('active');
      }
    });
  }

  selectSource.addEventListener('change', () => {
    currentSourceFilter = selectSource.value;
    updatePlatformTabsActiveUI();
    fetchRecommendations();
  });

  selectRating.addEventListener('change', () => fetchRecommendations());
  selectLanguage.addEventListener('change', () => fetchRecommendations());
  inputTopN.addEventListener('change', () => fetchRecommendations());
  btnRunRec.addEventListener('click', () => fetchRecommendations());

  platformTabs.forEach(tab => {
    tab.addEventListener('click', () => {
      currentSourceFilter = tab.dataset.source;
      selectSource.value = currentSourceFilter;
      updatePlatformTabsActiveUI();
      fetchRecommendations();
    });
  });

  function updatePlatformTabsActiveUI() {
    platformTabs.forEach(t => {
      if (t.dataset.source === currentSourceFilter) {
        t.classList.add('active');
      } else {
        t.classList.remove('active');
      }
    });
  }

  // --------------------------------------------------------------------------
  // FETCH RECOMMENDATIONS & STATIC FALLBACK ENGINE
  // --------------------------------------------------------------------------
  let latestRequest = 0;
  async function fetchRecommendations() {
    const requestId = ++latestRequest;
    const selectedTitle = selectTitleSearch.value.trim();
    const selectedGenre = selectGenre.value;
    const selectedRating = selectRating.value;
    const selectedLanguage = selectLanguage.value;
    const topN = Math.max(1, Math.min(100, parseInt(inputTopN.value, 10) || 10));
    const source = currentSourceFilter;

    cardsGrid.innerHTML = `
      <div class="trend-card-skeleton" style="height:140px; grid-column: 1 / -1;"></div>
      <div class="trend-card-skeleton" style="height:140px; grid-column: 1 / -1;"></div>
    `;

    try {
      if (catalogData.length) {
        runStaticFallbackSearch(selectedTitle, selectedGenre, source, selectedRating, selectedLanguage, topN);
        return;
      }
      const params = new URLSearchParams({
        title: selectedTitle,
        genre: selectedGenre,
        source: source,
        rating: selectedRating,
        language: selectedLanguage,
        top_n: topN,
      });

      const res = await fetch(`${API_BASE}/recommend?${params.toString()}`);
      if (res.ok) {
        const json = await res.json();
        if (requestId !== latestRequest) return;
        if (json.status === 'success') {
          if (selectedTitle && selectedTitle !== 'none') {
            queryHeading.textContent = `Recommendations for "${json.query_title || selectedTitle}"`;
          } else if (selectedGenre && selectedGenre !== 'all') {
            const formattedGenre = selectedGenre.charAt(0).toUpperCase() + selectedGenre.slice(1);
            const matchCount = json.total_matching !== undefined ? json.total_matching : json.recommendations.length;
            queryHeading.textContent = `${matchCount} titles in ${formattedGenre}`;
          } else {
            queryHeading.textContent = `All Top Recommended Titles`;
          }

          renderRecommendationCards(json.recommendations || [], json.mode);
          return;
        }
      }
      throw new Error('Switching to static fallback search');
    } catch (err) {
      if (catalogData.length === 0) {
        try {
          const resCat = await fetch('data/catalog.json?v=11');
          ({items: catalogData, cutoff, score_denominator: scoreDenominator,
            recent_detail_min_score: recentDetailMinScore, field_ranges: catalogFieldRanges} = await resCat.json());
        } catch (e) { }
      }
      if (requestId === latestRequest) {
        runStaticFallbackSearch(selectedTitle, selectedGenre, source, selectedRating, selectedLanguage, topN);
      }
    }
  }

  function runStaticFallbackSearch(selectedTitle, selectedGenre, sourceFilter, selectedRating, selectedLanguage, topN) {
    if (catalogData.length === 0) {
      cardsGrid.innerHTML = `<div style="color:var(--text-muted); padding:2rem;">No static dataset loaded.</div>`;
      return;
    }

    const byTitle = selectedTitle && selectedTitle.toLowerCase() !== 'none';
    const matches = (text, value) => !value || value === 'all' ||
      text.toLowerCase().split(' ').includes(value.toLowerCase());
    let filtered = catalogData.filter(item =>
      matches(item.genre, selectedGenre) && matches(item.source, sourceFilter) &&
      matches(item.language, selectedLanguage) &&
      (item.rating || 0) >= (parseFloat(selectedRating) || 0));

    if (byTitle) {
      const query = catalogData.find(item => item.title.toLowerCase() === selectedTitle.toLowerCase());
      filtered = query ? rankTitles(query, filtered, cutoff, scoreDenominator,
        recentDetailMinScore, catalogFieldRanges) : [];
      queryHeading.textContent = 'Recommendations for "' + selectedTitle + '"';
    } else {
      filtered.sort((a, b) => (b.rating || 0) - (a.rating || 0));
      queryHeading.textContent = selectedGenre && selectedGenre !== 'all'
        ? filtered.length + ' titles in ' + selectedGenre : 'All Top Recommended Titles';
    }
    renderRecommendationCards(filtered.slice(0, topN), byTitle ? 'title' : 'genre');
  }

  function renderRecommendationCards(recs, mode) {
    if (recs.length === 0) {
      cardsGrid.innerHTML = `
        <div style="grid-column:1/-1; text-align:center; padding:3rem; color:var(--text-muted); background:var(--bg-card); border-radius:var(--radius-md);">
          No matching recommendations found for the selected filters. Try adjusting your search or filter choices.
        </div>
      `;
      return;
    }

    cardsGrid.innerHTML = '';
    recs.forEach(item => {
      const card = document.createElement('button');
      card.className = 'recom-card';
      const simPercent = item.similarity_percent ?? 0;
      const sourceUpper = (item.source || 'NETFLIX').toUpperCase();

      const isGenreMode = (mode === 'genre') || (!selectTitleSearch.value);
      const simLabel = isGenreMode && !item.rating ? "Unrated" : isGenreMode ? `★ ${item.rating} Rating` : `${simPercent}% Similarity`;

      card.innerHTML = `
        <div class="card-poster-col">
          <span class="poster-fallback"></span><img class="card-poster-img" loading="lazy" alt="">
          <div class="card-poster-badge">${sourceUpper}</div>
        </div>
        <div class="card-info-col">
          <div>
            <h4 class="card-movie-title">${item.title}</h4>
            <p class="card-movie-desc">${item.description || 'A featured title matching textual features and similarity metrics.'}</p>
            <div class="card-tags">
              <span class="card-tag">${item.genre || 'Drama'}</span>
              <span class="card-tag">${item.language || 'English'}</span>
              <span class="card-tag">${item.duration ? item.duration + ' min' : 'Feature'}</span>
            </div>
          </div>
          <div class="card-sim-section">
            <div class="card-sim-label">${simLabel}</div>
            ${!isGenreMode && item.match_reason ? `<div class="card-match-reason">${item.match_reason}</div>` : ""}
            <div class="sim-progress-bar" ${isGenreMode ? "hidden" : ""}>
              <div class="sim-progress-fill" style="width: ${simPercent}%;"></div>
            </div>
          </div>
        </div>
      `;

      card.querySelector('.poster-fallback').textContent = item.title;
      setPoster(card.querySelector('img'), item, '110px');
      card.addEventListener('click', () => openModal(item));
      cardsGrid.appendChild(card);
    });
  }

  // Modal logic
  function openModal(item) {
    modal.querySelector('.poster-fallback').textContent = item.title;
    setPoster(document.getElementById('modal-poster'), item, '200px');
    document.getElementById('modal-title').textContent = item.name || item.title;
    document.getElementById('modal-desc').textContent = item.overview || item.description || 'Full movie overview and textual feature breakdown.';
    const simPercent = item.similarity_percent ?? 0;
    modal.querySelector('.modal-sim-bar-wrapper').hidden = item.similarity_percent == null;
    document.getElementById('modal-sim-text').textContent = item.similarity_percent == null ? '' : `${simPercent}% Cosine Similarity`;
    document.getElementById('modal-sim-progress').style.width = `${simPercent}%`;

    const chipsContainer = document.getElementById('modal-chips');
    chipsContainer.innerHTML = `
      <span class="card-tag">${item.genre || 'Drama'}</span>
      <span class="card-tag">${(item.source || '').toUpperCase()}</span>
      <span class="card-tag">${item.rating ? '★ ' + item.rating : 'Unrated'}</span>
      <span class="card-tag">${item.language || 'English'}</span>
    `;

    modal.showModal();
    schedule();
  }

  btnCloseModal.addEventListener('click', () => modal.close());
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.close();
  });
});

// Average weighted, field-level cosine scores; missing fields contribute zero.
function rankTitles(query, candidates, cutoff, denominator, recentDetailMinScore, fieldRanges) {
  const terms = new Map(query.indices.map((term, i) => [term, query.weights[i]]));
  const detailTerms = new Map(query.detail_indices.map((term, i) => [term, query.detail_weights[i]]));
  const results = [];
  for (const item of candidates) {
    if (item === query) continue;
    let score = 0;
    for (let i = 0; i < item.indices.length; i++) {
      score += (terms.get(item.indices[i]) || 0) * item.weights[i];
    }
    score = Number((score / denominator).toFixed(8));
    if (item.recent_low_vote) {
      let detail = 0;
      for (let i = 0; i < item.detail_indices.length; i++) {
        detail += (detailTerms.get(item.detail_indices[i]) || 0) * item.detail_weights[i];
      }
      if (detail / denominator < recentDetailMinScore) continue;
    }
    if (score >= cutoff) {
      const contributions = Object.entries(fieldRanges).map(([field, [start, stop]]) => {
        let contribution = 0;
        for (let i = 0; i < item.indices.length; i++) {
          if (item.indices[i] >= start && item.indices[i] < stop) {
            contribution += (terms.get(item.indices[i]) || 0) * item.weights[i];
          }
        }
        return [field, contribution];
      }).filter(([, contribution]) => contribution > 0);
      const labels = {title: 'Similar title wording', genre: 'Shared genres', keywords: 'Shared keywords', cast: 'Shared cast', description: 'Similar plot details', language: 'Same language'};
      const matchReason = contributions.sort((a, b) => b[1] - a[1])[0];
      results.push({...item, similarity_score: score, similarity_percent: Math.round(score * 100),
        match_reason: matchReason ? labels[matchReason[0]] : 'Shared content'});
    }
  }
  return results.sort((a, b) => Number(a.recent_low_vote) - Number(b.recent_low_vote) || b.similarity_score - a.similarity_score);
}

// Rotate a stable catalog order by UTC day, keeping alternate picks for failed images.
function dailyFilms(pool, day) {
  if (!pool.length) return [];
  const start = (day * 5) % pool.length;
  const ordered = pool.slice(start).concat(pool.slice(0, start));
  const genres = new Set();
  const picks = [];
  for (const film of ordered) {
    if (genres.has(film.genre)) continue;
    genres.add(film.genre);
    picks.push(film);
    if (picks.length === 5) break;
  }
  return picks.concat(ordered.filter(film => !picks.includes(film))).slice(0, 10);
}
