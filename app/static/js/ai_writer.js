/**
 * AI 작성기 프론트엔드 로직
 */

class AIWriter {
    constructor() {
        this.currentSessionId = null;
        this.currentTaskId = null;
        this.statusCheckInterval = null;
        this.autoSaveTimeout = null;
        this.gifPlayer = null;
        this.gifPlayerReady = false;
        this.gifTimeUpdateTimer = null;
        this.timeValidationTimeout = null; // 시간 검증 타임아웃
        this.videoDuration = null; // 영상 길이
        this.videoLoadSuccess = false; // 영상 불러오기 성공 여부
        this.specialtyCatalog = this._buildSpecialtyCatalog();
        
        this.init();
    }
    
    init() {
        this.bindEvents();
        this.loadRecentSessions();
        this.setupAutoSave();
        this.initSpecialtySelect();
        this._initDirectorPhoto();
        this._resetYoutubeGifSection(); // 초기 상태로 완전 초기화
        this._initWritingTypeToggle();
        this._loadSessionFromQuery();
    }

    // history 등에서 ?load_session=<id> 로 진입 시 해당 세션을 폼에 불러온다
    _loadSessionFromQuery() {
        const loadId = new URLSearchParams(window.location.search).get('load_session');
        if (loadId) {
            this.loadSession(parseInt(loadId));
        }
    }

    // 0단계 전문분야: 카탈로그
    _buildSpecialtyCatalog() {
        return [
            { group: '의학과', items: [
                '피부과','성형외과','정형외과','신경외과','내과','외과','흉부외과','마취통증의학과','소아청소년과','산부인과','비뇨의학과','안과','이비인후과','정신건강의학과','재활의학과','가정의학과','응급의학과','진단검사의학과','병리과','방사선종양학과','핵의학과'
            ]},
            { group: '치과 분야', items: [
                '치과보존과 (충치 치료)','치과교정과 (교정)','치과보철과 (틀니·크라운)','구강악안면외과 (사랑니, 턱 수술)','소아치과','치주과 (잇몸)','예방치과','구강내과','통합치의학과'
            ]},
            { group: '한방 분야', items: [
                '한방내과','한방부인과','한방소아과','침구과','한방재활의학과','사상체질과','한방신경정신과','한방안·이비인후·피부과'
            ]},
            { group: '기타 특수분야', items: [
                '검진센터 (건강검진 전문)','종양센터 (암 전문)','심뇌혈관센터','불임·난임센터','수면센터','의료미용센터 (미용성형, 피부시술)','통증클리닉','스포츠의학센터'
            ]}
        ];
    }

    // 0단계 전문분야: UI 초기화
    initSpecialtySelect() {
        const root = document.getElementById('specialtySelect');
        const dropdown = document.getElementById('specialtyDropdown');
        const list = document.getElementById('specialtyList');
        const search = document.getElementById('specialtySearch');
        const count = document.getElementById('specialtyCount');
        const closeBtn = document.getElementById('specialtyCloseBtn');
        const hidden = document.getElementById('specialtyValues');
        const placeholder = document.getElementById('specialtyPlaceholder');
        if (!root || !dropdown || !list || !search || !count || !closeBtn || !hidden) return;

        const maxSelect = 3;
        let selected = [];

        const renderChips = () => {
            root.innerHTML = '';
            if (selected.length === 0) {
                const span = document.createElement('span');
                span.id = 'specialtyPlaceholder';
                span.className = 'text-gray-400';
                span.textContent = '전문분야를 검색해 선택하세요…';
                root.appendChild(span);
            } else {
                selected.forEach((name) => {
                    const chip = document.createElement('span');
                    chip.className = 'specialty-chip';
                    chip.title = name;
                    chip.innerHTML = `${name}<button type="button" class="remove" aria-label="remove">×</button>`;
                    chip.querySelector('.remove').addEventListener('click', (e) => {
                        e.stopPropagation();
                        selected = selected.filter(v => v !== name);
                        hidden.value = JSON.stringify(selected);
                        updateCount();
                        renderChips();
                        renderList(search.value.trim());
                    });
                    root.appendChild(chip);
                });
            }
        };

        const updateCount = () => {
            count.textContent = `${selected.length} / ${maxSelect} 선택`;
        };

        const renderList = (query = '') => {
            const q = (query || '').toLowerCase();
            list.innerHTML = '';
            this.specialtyCatalog.forEach(({group, items}) => {
                const matched = items.filter(it => it.toLowerCase().includes(q));
                if (matched.length === 0) return;
                const header = document.createElement('div');
                header.className = 'specialty-group';
                header.textContent = group;
                list.appendChild(header);
                matched.forEach(name => {
                    const item = document.createElement('div');
                    const isSelected = selected.includes(name);
                    item.className = `specialty-item ${isSelected ? 'selected' : ''}`;
                    item.setAttribute('role', 'option');
                    item.setAttribute('aria-selected', isSelected ? 'true' : 'false');
                    item.innerHTML = `<span class="truncate">${name}</span>` + (isSelected ? '<i class="fas fa-check text-orange-500"></i>' : '<i class="fas fa-plus text-gray-300"></i>');
                    item.addEventListener('click', () => {
                        if (!isSelected && selected.length >= maxSelect) {
                            this.showAlert(`최대 ${maxSelect}개까지 선택할 수 있습니다.`, 'error');
                            return;
                        }
                        if (isSelected) {
                            selected = selected.filter(v => v !== name);
                        } else {
                            selected = [...selected, name];
                        }
                        hidden.value = JSON.stringify(selected);
                        updateCount();
                        renderChips();
                        renderList(search.value.trim());
                    });
                    list.appendChild(item);
                });
            });
        };

        const open = () => {
            dropdown.classList.remove('hidden');
            root.setAttribute('aria-expanded', 'true');
            setTimeout(() => search.focus(), 0);
            renderList('');
            updateCount();
        };
        const close = () => {
            dropdown.classList.add('hidden');
            root.setAttribute('aria-expanded', 'false');
        };

        root.addEventListener('click', () => {
            if (dropdown.classList.contains('hidden')) open(); else close();
        });
        closeBtn.addEventListener('click', close);
        search.addEventListener('input', (e) => renderList(e.target.value));
        document.addEventListener('click', (e) => {
            if (!e.target.closest('#specialtyDropdown') && !e.target.closest('#specialtySelect')) close();
        });
        root.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                if (dropdown.classList.contains('hidden')) open(); else close();
            }
            if (e.key === 'Escape') close();
        });

        // 초기 렌더링
        try {
            selected = JSON.parse(hidden.value || '[]');
            if (!Array.isArray(selected)) selected = [];
        } catch (_) { selected = []; }
        renderChips();
        updateCount();
    }

    _getSelectedSpecialties() {
        try {
            const v = document.getElementById('specialtyValues')?.value || '[]';
            const arr = JSON.parse(v);
            return Array.isArray(arr) ? arr.slice(0, 3) : [];
        } catch (_) { return []; }
    }

    _setSelectedSpecialties(arr) {
        const hidden = document.getElementById('specialtyValues');
        if (!hidden) return;
        const normalized = Array.isArray(arr) ? arr.slice(0, 3) : [];
        hidden.value = JSON.stringify(normalized);
        // 칩 UI 수동 재렌더 (리스너 중복 방지)
        const root = document.getElementById('specialtySelect');
        if (!root) return;
        const updateHidden = () => {
            hidden.value = JSON.stringify(selected);
            const count = document.getElementById('specialtyCount');
            if (count) count.textContent = `${selected.length} / 3 선택`;
        };
        let selected = normalized.slice();
        root.innerHTML = '';
        if (selected.length === 0) {
            const span = document.createElement('span');
            span.id = 'specialtyPlaceholder';
            span.className = 'text-gray-400';
            span.textContent = '전문분야를 검색해 선택하세요…';
            root.appendChild(span);
        } else {
            selected.forEach((name) => {
                const chip = document.createElement('span');
                chip.className = 'specialty-chip';
                chip.title = name;
                chip.innerHTML = `${name}<button type="button" class="remove" aria-label="remove">×</button>`;
                chip.querySelector('.remove').addEventListener('click', (e) => {
                    e.stopPropagation();
                    selected = selected.filter(v => v !== name);
                    root.removeChild(chip);
                    if (selected.length === 0) {
                        const span = document.createElement('span');
                        span.id = 'specialtyPlaceholder';
                        span.className = 'text-gray-400';
                        span.textContent = '전문분야를 검색해 선택하세요…';
                        root.appendChild(span);
                    }
                    updateHidden();
                });
                root.appendChild(chip);
            });
            updateHidden();
        }
    }
    
    bindEvents() {
        // 폼 제출 이벤트
        const blogForm = document.getElementById('blogForm');
        if (blogForm) {
            blogForm.addEventListener('submit', (e) => this.handleFormSubmit(e));
        }
        
        // 템플릿 저장 버튼들 (여러 개 지원)
        const saveTemplateButtons = document.querySelectorAll('.save-template-btn');
        if (saveTemplateButtons && saveTemplateButtons.length > 0) {
            saveTemplateButtons.forEach((btn) => {
                btn.addEventListener('click', (e) => {
                    e.preventDefault();
                    this.saveSession();
                });
            });
        } else {
            // 레거시 단일 버튼 호환
            const saveTemplateBtn = document.getElementById('saveTemplateBtn');
            if (saveTemplateBtn) {
                saveTemplateBtn.addEventListener('click', () => this.saveSession());
            }
        }
        
        // 세션 불러오기 버튼들
        document.addEventListener('click', (e) => {
            if (e.target.classList.contains('load-session-btn')) {
                const sessionId = parseInt(e.target.dataset.sessionId);
                this.loadSession(sessionId);
            }
            
            if (e.target.classList.contains('delete-session-btn')) {
                const sessionId = parseInt(e.target.dataset.sessionId);
                this.deleteSession(sessionId);
            }
            
            // 제목 선택: 클릭한 요소가 title-suggestion이거나 그 자식인 경우
            const titleElement = e.target.closest('.title-suggestion');
            if (titleElement) {
                this.selectTitle(titleElement);
            }
        });
        
        // 입력 필드 이벤트 리스너 (자동저장 제거됨)
        
        // 유튜브 자동 입력 버튼
        const autofillBtn = document.getElementById('autofillFromYoutubeBtn');
        if (autofillBtn) {
            autofillBtn.addEventListener('click', async () => {
                const urlInput = document.getElementById('youtubeUrl');
                const localLoading = document.getElementById('autofillLoading');
                const url = (urlInput?.value || '').trim();
                if (!url) {
                    this.showAlert('유튜브 링크를 입력하세요.', 'error');
                    return;
                }
                try {
                    // 국소 로딩바 표시
                    if (localLoading) localLoading.classList.remove('hidden');
                    this.showLoading(true);
                    const resp = await fetch('/blog/ai-writer/api/autofill-from-youtube', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ url })
                    });
                    const result = await resp.json();
                    if (!result.success) throw new Error(result.error || '자동 입력 실패');
                    const d = result.data || {};
                    this.setInputValue('topic', d.topic || '');
                    this.setInputValue('target_audience', d.target_audience || '');
                    this.setInputValue('key_message', d.key_message || '');
                    this.setInputValue('keywords', d.keywords || '');
                    // 키워드 태그 즉시 반영
                    const keywordsInput = document.getElementById('keywords');
                    const keywordTags = document.getElementById('keywordTags');
                    if (keywordsInput && keywordTags) {
                        const keywords = (keywordsInput.value || '').split(/[,#\s]+/).filter(k => k.trim());
                        keywordTags.innerHTML = '';
                        keywords.slice(0, 5).forEach(keyword => {
                            if (keyword.trim()) {
                                const tag = document.createElement('span');
                                tag.className = 'keyword-tag';
                                tag.textContent = '#' + keyword.trim();
                                keywordTags.appendChild(tag);
                            }
                        });
                    }
                    this.showAlert('유튜브 링크 기반으로 1단계를 채웠습니다!', 'success');
                } catch (err) {
                    console.error(err);
                    this.showAlert(err.message || '자동 입력 중 오류가 발생했습니다.', 'error');
                } finally {
                    // 국소 로딩바 숨김
                    if (localLoading) localLoading.classList.add('hidden');
                    this.showLoading(false);
                }
            });
        }

        // 블로그 자동 입력 버튼 (네이버 등)
        const autofillFromBlogBtn = document.getElementById('autofillFromBlogBtn');
        if (autofillFromBlogBtn) {
            autofillFromBlogBtn.addEventListener('click', async () => {
                const urlInput = document.getElementById('blogUrl');
                const localLoading = document.getElementById('blogAutofillLoading');
                const normalizedWrap = document.getElementById('normalizedBlogUrlWrap');
                const normalizedEl = document.getElementById('normalizedBlogUrl');
                const url = (urlInput?.value || '').trim();
                if (!url) {
                    this.showAlert('블로그 링크를 입력하세요.', 'error');
                    return;
                }
                try {
                    if (localLoading) localLoading.classList.remove('hidden');
                    this.showLoading(true);
                    const resp = await fetch('/blog/ai-writer/api/autofill-from-blog', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ url })
                    });
                    const result = await resp.json();
                    if (!result.success) throw new Error(result.error || '자동 입력 실패');

                    const d = result.data || {};
                    this.setInputValue('topic', d.topic || '');
                    this.setInputValue('target_audience', d.target_audience || '');
                    this.setInputValue('key_message', d.key_message || '');
                    this.setInputValue('keywords', d.keywords || '');

                    // 키워드 태그 즉시 반영
                    const keywordsInput = document.getElementById('keywords');
                    const keywordTags = document.getElementById('keywordTags');
                    if (keywordsInput && keywordTags) {
                        const keywords = (keywordsInput.value || '').split(/[,#\s]+/).filter(k => k.trim());
                        keywordTags.innerHTML = '';
                        keywords.slice(0, 5).forEach(keyword => {
                            if (keyword.trim()) {
                                const tag = document.createElement('span');
                                tag.className = 'keyword-tag';
                                tag.textContent = '#' + keyword.trim();
                                keywordTags.appendChild(tag);
                            }
                        });
                    }

                    // 정규화 URL 표시
                    if (normalizedEl && normalizedWrap) {
                        const norm = result.normalized_url || '';
                        if (norm) {
                            normalizedEl.textContent = norm;
                            normalizedWrap.classList.remove('hidden');
                        } else {
                            normalizedWrap.classList.add('hidden');
                        }
                    }

                    this.showAlert('블로그 링크 기반으로 1단계를 채웠습니다!', 'success');
                } catch (err) {
                    console.error(err);
                    this.showAlert(err.message || '자동 입력 중 오류가 발생했습니다.', 'error');
                } finally {
                    if (localLoading) localLoading.classList.add('hidden');
                    this.showLoading(false);
                }
            });
        }

        // 4단계: 유튜브 미리보기 및 시간 선택 UX
        const gifStartList = document.getElementById('gifStartList');
        const addGifStartBtn = document.getElementById('addGifStartBtn');
        const gifPreviewBtn = document.getElementById('gifPreviewBtn');
        const gifAddNowBtn = document.getElementById('gifAddNowBtn');
        const gifYoutubeUrlInput = document.getElementById('gifYoutubeUrl');
        
        // 유튜브 URL 입력 시 전체 초기화
        if (gifYoutubeUrlInput) {
            gifYoutubeUrlInput.addEventListener('input', () => {
                this._resetYoutubeGifSection();
            });
        }
        const gifPlayerContainer = document.getElementById('gifPlayerContainer');
        const gifCurrentTimeLabel = null; // 라벨 제거, 버튼 텍스트에 표시

        if (gifStartList) {
            // 엔터로 행 추가
            gifStartList.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && (e.target.classList.contains('gif-h') || e.target.classList.contains('gif-m') || e.target.classList.contains('gif-s'))) {
                    e.preventDefault();
                    this._appendGifStartInput(gifStartList);
                }
            });
            // 삭제 버튼 처리(이벤트 위임)
            gifStartList.addEventListener('click', (e) => {
                if (e.target.closest('.remove-gif-start')) {
                    const row = e.target.closest('.gif-time-row');
                    if (row) row.remove();
                }
            });
            // 시간 입력 실시간 검증 (이벤트 위임)
            gifStartList.addEventListener('input', (e) => {
                if (e.target.classList.contains('gif-h') || e.target.classList.contains('gif-m') || e.target.classList.contains('gif-s')) {
                    const row = e.target.closest('.gif-time-row');
                    if (row) {
                        // 약간의 지연을 두고 검증 (사용자가 입력을 완료할 시간 제공)
                        clearTimeout(this.timeValidationTimeout);
                        this.timeValidationTimeout = setTimeout(() => {
                            this._validateGifTimeRow(row);
                        }, 500);
                    }
                }
            });
            // 포커스 아웃 시에도 검증
            gifStartList.addEventListener('blur', (e) => {
                if (e.target.classList.contains('gif-h') || e.target.classList.contains('gif-m') || e.target.classList.contains('gif-s')) {
                    const row = e.target.closest('.gif-time-row');
                    if (row) {
                        this._validateGifTimeRow(row);
                    }
                }
            }, true);
        }
        if (addGifStartBtn && gifStartList) {
            addGifStartBtn.addEventListener('click', () => this._appendGifStartInput(gifStartList));
        }
        if (gifPreviewBtn) {
            gifPreviewBtn.addEventListener('click', async () => {
                const url = (gifYoutubeUrlInput?.value || '').trim();
                if (!url) {
                    this.showAlert('유튜브 링크를 입력하세요.', 'error');
                    return;
                }
                const videoId = this._extractYouTubeVideoId(url);
                if (!videoId) {
                    this.showAlert('유효한 유튜브 링크가 아닙니다.', 'error');
                    return;
                }
                
                // 불러오기 버튼 로딩 상태로 변경
                const originalHtml = gifPreviewBtn.innerHTML;
                gifPreviewBtn.disabled = true;
                gifPreviewBtn.innerHTML = '<i class="fas fa-spinner fa-spin mr-1"></i>불러오는 중...';
                
                try {
                    await this._ensureYoutubeApi();
                    this._initGifPlayer(videoId);
                    if (gifPlayerContainer) gifPlayerContainer.classList.remove('hidden');
                    if (gifAddNowBtn) gifAddNowBtn.disabled = true; // 준비되면 해제됨
                    // 시간 표시 주기적 업데이트
                    if (this.gifTimeUpdateTimer) clearInterval(this.gifTimeUpdateTimer);
                    this.gifTimeUpdateTimer = setInterval(() => {
                        if (this.gifPlayer && typeof this.gifPlayer.getCurrentTime === 'function') {
                            const sec = this.gifPlayer.getCurrentTime() || 0;
                            const text = `현재 시각 ${this._formatTimeHMS(sec)} 추가`;
                            const btn = document.getElementById('gifAddNowBtn');
                            if (btn) btn.innerHTML = `<i class="fas fa-plus-circle mr-1"></i>${text}`;
                        }
                    }, 250);
                    
                    // 성공 시 상태 업데이트
                    this.videoLoadSuccess = true;
                    
                } catch (e) {
                    console.error(e);
                    this.showAlert('영상 정보를 불러오지 못했습니다.', 'error');
                    this.videoLoadSuccess = false;
                    this._disableGifTimeInputs();
                    this._showGifInputStatus('영상 불러오기 실패 - 다른 링크를 시도해보세요', 'error');
                } finally {
                    // 버튼 원상복구
                    gifPreviewBtn.disabled = false;
                    gifPreviewBtn.innerHTML = originalHtml;
                }
            });
        }
        if (gifAddNowBtn) {
            gifAddNowBtn.addEventListener('click', () => {
                if (!this.gifPlayerReady || !this.gifPlayer) return;
                const currentSec = Math.max(0, Math.floor(this.gifPlayer.getCurrentTime() || 0));
                const h = Math.floor(currentSec / 3600);
                const m = Math.floor((currentSec % 3600) / 60);
                const s = currentSec % 60;
                this._appendGifStartInput(gifStartList, { h, m, s, focus: false });
                this.showAlert('현재 시각을 추가했습니다.', 'success');
            });
        }
        // 스페이스로 재생/일시정지 토글
        document.addEventListener('keydown', (e) => {
            const isSpace = e.code === 'Space' || e.key === ' ';
            if (!isSpace) return;
            // 플레이어 영역이 보일 때만 처리
            if (!gifPlayerContainer || gifPlayerContainer.classList.contains('hidden')) return;
            // 입력 중이 아닐 때만
            const active = document.activeElement;
            if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA')) return;
            if (this.gifPlayer && this.gifPlayerReady) {
                e.preventDefault();
                const state = this.gifPlayer.getPlayerState();
                if (state === window.YT.PlayerState.PLAYING) this.gifPlayer.pauseVideo();
                else this.gifPlayer.playVideo();
            }
        });
    }

    _initWritingTypeToggle() {
        const hidden = document.getElementById('writingType');
        const btnConv = document.getElementById('writingTypeConversionBtn');
        const btnInfo = document.getElementById('writingTypeInfoBtn');
        if (!hidden || !btnConv || !btnInfo) return;

        const setActive = (type) => {
            hidden.value = type;
            if (type === 'conversion') {
                btnConv.className = 'px-4 py-2 text-sm font-medium bg-orange-50 text-orange-700 border-r border-gray-200 focus:outline-none';
                btnInfo.className = 'px-4 py-2 text-sm font-medium bg-white text-gray-700 focus:outline-none';
            } else {
                btnConv.className = 'px-4 py-2 text-sm font-medium bg-white text-gray-700 border-r border-gray-200 focus:outline-none';
                btnInfo.className = 'px-4 py-2 text-sm font-medium bg-orange-50 text-orange-700 focus:outline-none';
            }
        };

        btnConv.addEventListener('click', () => setActive('conversion'));
        btnInfo.addEventListener('click', () => setActive('informational'));
        // 초기 상태
        setActive(hidden.value || 'conversion');
    }

    // 5단계: 원장님 사진 업로드 UI 초기화
    _initDirectorPhoto() {
        const fileInput = document.getElementById('directorPhotoInput');
        const selectBtn = document.getElementById('selectDirectorPhotoBtn');
        const uploadBtn = document.getElementById('uploadDirectorPhotoBtn');
        const removeBtn = document.getElementById('removeDirectorPhotoBtn');
        const previewWrap = document.getElementById('directorPhotoPreviewWrap');
        const previewImg = document.getElementById('directorPhotoPreview');
        const hiddenPath = document.getElementById('directorPhotoPath');

        if (!fileInput || !selectBtn || !uploadBtn || !hiddenPath) return;

        // 무료 사용자도 업로드 가능: 구독 상태에 따른 잠금 제거

        selectBtn.addEventListener('click', () => fileInput.click());

        fileInput.addEventListener('change', () => {
            const file = fileInput.files && fileInput.files[0];
            if (!file) {
                uploadBtn.disabled = true;
                return;
            }
            // 간단 검증
            const okTypes = ['image/jpeg', 'image/png', 'image/webp'];
            if (!okTypes.includes(file.type)) {
                this.showAlert('JPG, PNG, WEBP 형식만 업로드 가능합니다.', 'error');
                fileInput.value = '';
                uploadBtn.disabled = true;
                return;
            }
            if (file.size > 10 * 1024 * 1024) {
                this.showAlert('파일 용량이 10MB를 초과합니다.', 'error');
                fileInput.value = '';
                uploadBtn.disabled = true;
                return;
            }
            // 미리보기
            if (previewImg && previewWrap) {
                const url = URL.createObjectURL(file);
                previewImg.src = url;
                previewWrap.classList.remove('hidden');
            }
            uploadBtn.disabled = false;
        });

        uploadBtn.addEventListener('click', async () => {
            const file = fileInput.files && fileInput.files[0];
            if (!file) return;
            try {
                uploadBtn.disabled = true;
                const form = new FormData();
                form.append('file', file);
                const resp = await fetch('/blog/ai-writer/api/upload-director-photo', {
                    method: 'POST',
                    body: form
                });
                const result = await resp.json();
                if (!result.success) throw new Error(result.error || '업로드 실패');
                const { path } = result;
                hiddenPath.value = path || '';
                this.showAlert('원장님 사진이 업로드되었습니다.', 'success');
                if (removeBtn) removeBtn.classList.remove('hidden');
            } catch (e) {
                console.error(e);
                this.showAlert(e.message || '업로드 중 오류가 발생했습니다.', 'error');
            } finally {
                uploadBtn.disabled = false;
            }
        });

        if (removeBtn) {
            removeBtn.addEventListener('click', () => {
                hiddenPath.value = '';
                if (previewImg) previewImg.src = '';
                if (previewWrap) previewWrap.classList.add('hidden');
                if (fileInput) fileInput.value = '';
                removeBtn.classList.add('hidden');
            });
        }
    }
    
    // 폼 제출 처리
    async handleFormSubmit(e) {
        e.preventDefault();
        // 원장님 사진이 선택되었지만 업로드 버튼을 누르지 않아 경로가 없는 경우 자동 업로드
        await this._ensureDirectorPhotoUploadedIfNeeded();

        const formData = this.collectFormData();
        
        // 기본 유효성 검사
        if (!formData.topic.trim()) {
            this.showAlert('포스팅 주제를 입력해주세요.', 'error');
            return;
        }
        
        try {
            // 로딩 시작
            this.showLoading(true);
            // 상단으로 스크롤
            window.scrollTo({ top: 0, behavior: 'smooth' });
            this.hideResults();
            
            // 콘텐츠 생성 API 호출
            const response = await fetch('/blog/ai-writer/api/generate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    ...formData,
                    session_id: this.currentSessionId
                })
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.currentTaskId = result.task_id;
                this.showAlert('콘텐츠 생성이 시작되었습니다!', 'success');
                this.startStatusCheck();
            } else {
                throw new Error(result.error || '콘텐츠 생성에 실패했습니다.');
            }
            
        } catch (error) {
            console.error('폼 제출 오류:', error);
            this.showAlert(error.message, 'error');
            this.showLoading(false);
        }
    }

    // 원장님 사진 자동 업로드 (경로 비어 있고 파일만 선택된 경우)
    async _ensureDirectorPhotoUploadedIfNeeded() {
        try {
            const fileInput = document.getElementById('directorPhotoInput');
            const hiddenPath = document.getElementById('directorPhotoPath');
            if (!fileInput || !hiddenPath) return;
            const file = fileInput.files && fileInput.files[0];
            if (!file) return;
            if ((hiddenPath.value || '').trim()) return;

            const okTypes = ['image/jpeg', 'image/png', 'image/webp'];
            if (!okTypes.includes(file.type)) return;
            if (file.size > 10 * 1024 * 1024) return;

            const form = new FormData();
            form.append('file', file);
            const resp = await fetch('/blog/ai-writer/api/upload-director-photo', { method: 'POST', body: form });
            const result = await resp.json();
            if (result && result.success && result.path) {
                hiddenPath.value = result.path;
                const previewWrap = document.getElementById('directorPhotoPreviewWrap');
                const previewImg = document.getElementById('directorPhotoPreview');
                const removeBtn = document.getElementById('removeDirectorPhotoBtn');
                if (previewImg && previewWrap) {
                    previewImg.src = result.path;
                    previewWrap.classList.remove('hidden');
                }
                if (removeBtn) removeBtn.classList.remove('hidden');
            }
        } catch (err) {
            console.warn('원장님 사진 자동 업로드 실패(무시):', err);
        }
    }
    
    // 폼 데이터 수집
    collectFormData() {
        return {
            // 0단계 데이터
            branding_info: document.getElementById('brandingInfo').value,
            specialties: this._getSelectedSpecialties(),
            writing_type: (document.getElementById('writingType')?.value || 'conversion'),
            
            // 1단계 데이터
            topic: document.getElementById('topic').value,
            target_audience: document.getElementById('target_audience').value,
            key_message: document.getElementById('key_message').value,
            keywords: document.getElementById('keywords').value,
            
            // 2단계 데이터 (옵션 설정)
            tone: document.querySelector('input[name="tone"]:checked').value,
            generate_images: document.getElementById('generateImages').checked,
            include_disclaimer: document.getElementById('includeDisclaimer').checked,
            
            // 3단계 데이터 (세부 설정)
            length: document.querySelector('input[name="length"]:checked').value,
            reference_style: document.getElementById('referenceStyle').value,

            // 4단계 데이터 (유튜브 → GIF) - 영상이 성공적으로 불러와진 경우만
            youtube_url_for_gif: this.videoLoadSuccess ? (document.getElementById('gifYoutubeUrl')?.value || '').trim() : '',
            youtube_start_at_list: this.videoLoadSuccess ? this._collectGifStartTimes() : [],

            // 5단계 데이터 (원장님 사진 경로)
            director_photo_path: (document.getElementById('directorPhotoPath')?.value || '').trim()
        };
    }
    
    // 폼 데이터를 단계별로 분리
    collectStepData() {
        const formData = this.collectFormData();
        
        return {
            step0_data: {
                branding_info: formData.branding_info,
                specialties: formData.specialties
            },
            step1_data: {
                topic: formData.topic,
                target_audience: formData.target_audience,
                key_message: formData.key_message,
                keywords: formData.keywords
            },
            step2_data: {
                tone: formData.tone,
                generate_images: formData.generate_images,
                include_disclaimer: formData.include_disclaimer
            },
            step3_data: {
                length: formData.length,
                reference_style: formData.reference_style
            },
            // 5단계는 세션에 경로만 저장
            step5_data: {
                director_photo_path: formData.director_photo_path || ''
            }
        };
    }

    // GIF 시작 시각 입력 행 추가 (H:M:S 숫자 입력)
    _appendGifStartInput(container, options = {}) {
        if (!container) return;
        const { h = 0, m = 0, s = 0, focus = true } = options;
        const row = document.createElement('div');
        row.className = 'gif-time-row';
        row.innerHTML = `
            <div class="flex items-center space-x-1 mb-1">
                <div class="flex items-center space-x-1">
                    <input type="number" min="0" max="23" value="${Number(h) || 0}" class="form-input w-16 text-center gif-h" placeholder="시">
                    <span class="text-gray-400">:</span>
                    <input type="number" min="0" max="59" value="${Number(m) || 0}" class="form-input w-16 text-center gif-m" placeholder="분">
                    <span class="text-gray-400">:</span>
                    <input type="number" min="0" max="59" value="${Number(s) || 0}" class="form-input w-16 text-center gif-s" placeholder="초">
                </div>
                <button type="button" class="ml-2 px-3 py-2 text-red-600 hover:text-red-700 remove-gif-start" title="삭제">
                    <i class="fas fa-minus"></i>
                </button>
            </div>
        `;
        container.appendChild(row);
        
        // 새로 추가된 행도 즉시 검증
        if (this.videoDuration) {
            this._validateGifTimeRow(row);
        }
        
        if (focus) {
            const hInput = row.querySelector('.gif-h');
            if (hInput) hInput.focus();
        }
    }

    // 4단계: 입력된 시간 수집 (H:M:S) 또는 구 텍스트 입력 호환
    _collectGifStartTimes() {
        const rows = Array.from(document.querySelectorAll('#gifStartList .gif-time-row'));
        const times = rows.map((row) => {
            const h = Math.max(0, parseInt(row.querySelector('.gif-h')?.value || '0', 10));
            const m = Math.min(59, Math.max(0, parseInt(row.querySelector('.gif-m')?.value || '0', 10)));
            const s = Math.min(59, Math.max(0, parseInt(row.querySelector('.gif-s')?.value || '0', 10)));
            
            // 영상 길이 검증 (있는 경우)
            if (this.videoDuration) {
                const inputSeconds = this._timeToSeconds(h, m, s);
                // GIF가 5초이므로 영상 길이에서 5초를 뺀 시간이 최대 시작 시간
        const maxSeconds = Math.floor(this.videoDuration - 5);
                
                if (inputSeconds > maxSeconds) {
                    const { h: maxH, m: maxM, s: maxS } = this._secondsToHMS(maxSeconds);
                    console.warn(`시간 ${h}:${m}:${s}이 영상 길이를 초과하여 ${maxH}:${maxM}:${maxS}로 조정됨`);
                    return this._pad(maxH) + ':' + this._pad(maxM) + ':' + this._pad(maxS);
                }
            }
            
            return this._pad(h) + ':' + this._pad(m) + ':' + this._pad(s);
        }).filter(Boolean);
        // 구 방식 입력이 남아있다면 함께 포함
        const legacy = Array.from(document.querySelectorAll('.gif-start-input'))
            .map(input => (input.value || '').trim())
            .filter(v => v);
        return [...times, ...legacy];
    }

    _pad(num) { return String(num).padStart(2, '0'); }
    _formatTimeHMS(secFloat) {
        const sec = Math.max(0, Math.floor(secFloat || 0));
        const h = Math.floor(sec / 3600);
        const m = Math.floor((sec % 3600) / 60);
        const s = sec % 60;
        return (h > 0 ? this._pad(h) + ':' : '') + this._pad(m) + ':' + this._pad(s);
    }

    // 영상 길이 정보를 UI에 표시
    _updateVideoDurationUI() {
        if (!this.videoDuration) return;
        
        const duration = this._formatTimeHMS(this.videoDuration);
        const durationInfo = document.createElement('div');
        durationInfo.id = 'videoDurationInfo';
        
        // 영상이 너무 짧은 경우 경고 표시
        if (this.videoDuration < 5) {
            durationInfo.className = 'text-sm text-red-600 mt-2 bg-red-50 px-3 py-2 rounded border border-red-200';
            durationInfo.innerHTML = `
                <i class="fas fa-exclamation-triangle text-red-500 mr-1"></i>
                영상 길이: <strong>${duration}</strong>
                <span class="text-xs text-red-500 ml-2">(영상이 5초보다 짧아 GIF 생성이 불가능합니다)</span>
            `;
        } else {
            durationInfo.className = 'text-sm text-gray-600 mt-2 bg-blue-50 px-3 py-2 rounded border border-blue-200';
            durationInfo.innerHTML = `
                <i class="fas fa-clock text-blue-500 mr-1"></i>
                영상 길이: <strong>${duration}</strong>
                <span class="text-xs text-gray-500 ml-2">(입력 시간이 이 시간을 초과하면 자동 조정됩니다)</span>
            `;
        }
        
        // 기존 정보가 있으면 교체, 없으면 추가
        const existingInfo = document.getElementById('videoDurationInfo');
        if (existingInfo) {
            existingInfo.replaceWith(durationInfo);
        } else {
            const playerContainer = document.getElementById('gifPlayerContainer');
            if (playerContainer) {
                playerContainer.appendChild(durationInfo);
            }
        }
    }

    // 시분초를 초 단위로 변환
    _timeToSeconds(h, m, s) {
        return (h * 3600) + (m * 60) + s;
    }

    // 초 단위를 시분초로 변환
    _secondsToHMS(totalSeconds) {
        // 소수점 버림 처리
        const total = Math.floor(totalSeconds);
        const h = Math.floor(total / 3600);
        const m = Math.floor((total % 3600) / 60);
        const s = total % 60;
        return { h, m, s };
    }

    // 모든 GIF 시간 입력 검증
    _validateAllGifTimes() {
        const rows = document.querySelectorAll('#gifStartList .gif-time-row');
        rows.forEach(row => this._validateGifTimeRow(row));
    }

    // 개별 GIF 시간 입력 행 검증
    _validateGifTimeRow(row) {
        if (!this.videoDuration || !row) return;
        
        const hInput = row.querySelector('.gif-h');
        const mInput = row.querySelector('.gif-m');
        const sInput = row.querySelector('.gif-s');
        
        if (!hInput || !mInput || !sInput) return;
        
        const h = parseInt(hInput.value) || 0;
        const m = parseInt(mInput.value) || 0;
        const s = parseInt(sInput.value) || 0;
        
        const inputSeconds = this._timeToSeconds(h, m, s);
        
        // 영상이 5초보다 짧은 경우
        if (this.videoDuration < 5) {
            this._showTimeWarning(row, 0, '영상이 5초보다 짧아 GIF 생성이 불가능합니다.');
            return;
        }
        
        // GIF가 5초이므로 영상 길이에서 5초를 뺀 시간이 최대 시작 시간
        const maxSeconds = Math.floor(this.videoDuration - 5);
        
        // 시간 초과 시 경고 표시 및 자동 조정
        if (inputSeconds > maxSeconds) {
            this._showTimeWarning(row, maxSeconds);
            this._adjustTimeToMax(row, maxSeconds);
        } else {
            this._clearTimeWarning(row);
        }
    }

    // 시간 초과 경고 표시
    _showTimeWarning(row, maxSeconds, customMessage = null) {
        // 기존 경고 제거
        this._clearTimeWarning(row);
        
        const warning = document.createElement('div');
        warning.className = 'time-warning text-xs text-red-600 mt-1 flex items-center';
        
        if (customMessage) {
            warning.innerHTML = `
                <i class="fas fa-exclamation-triangle mr-1"></i>
                ${customMessage}
            `;
        } else {
            warning.innerHTML = `
                <i class="fas fa-exclamation-triangle mr-1"></i>
                영상 길이를 초과합니다. 최대 ${this._formatTimeHMS(maxSeconds)}까지 가능합니다.
            `;
        }
        
        row.appendChild(warning);
    }

    // 시간 경고 제거
    _clearTimeWarning(row) {
        const warning = row.querySelector('.time-warning');
        if (warning) {
            warning.remove();
        }
    }

    // 시간을 최대값으로 자동 조정
    _adjustTimeToMax(row, maxSeconds) {
        const { h, m, s } = this._secondsToHMS(maxSeconds);
        
        const hInput = row.querySelector('.gif-h');
        const mInput = row.querySelector('.gif-m');
        const sInput = row.querySelector('.gif-s');
        
        if (hInput) hInput.value = h;
        if (mInput) mInput.value = m;
        if (sInput) sInput.value = s;
        
        // 입력 필드 하이라이트
        [hInput, mInput, sInput].forEach(input => {
            if (input) {
                input.style.backgroundColor = '#fef2f2';
                input.style.borderColor = '#f87171';
                setTimeout(() => {
                    input.style.backgroundColor = '';
                    input.style.borderColor = '';
                }, 2000);
            }
        });
    }

    // GIF 시간 입력 필드들 비활성화
    _disableGifTimeInputs() {
        const inputs = document.querySelectorAll('#gifStartList input[type="number"], #addGifStartBtn, #gifAddNowBtn');
        inputs.forEach(input => {
            input.disabled = true;
            if (input.classList.contains('form-input')) {
                input.style.backgroundColor = '#f9fafb';
                input.style.color = '#9ca3af';
            }
        });
        
        // 비활성화 안내 메시지 표시
        this._showGifInputStatus('영상을 먼저 불러오세요', 'disabled');
    }

    // GIF 시간 입력 필드들 활성화
    _enableGifTimeInputs() {
        const inputs = document.querySelectorAll('#gifStartList input[type="number"], #addGifStartBtn, #gifAddNowBtn');
        inputs.forEach(input => {
            input.disabled = false;
            if (input.classList.contains('form-input')) {
                input.style.backgroundColor = '';
                input.style.color = '';
            }
        });
        
        // 활성화 안내 메시지 표시
        this._showGifInputStatus('시간을 입력할 수 있습니다', 'enabled');
    }

    // GIF 입력 상태 메시지 표시
    _showGifInputStatus(message, type) {
        // 기존 상태 메시지 제거
        const existingStatus = document.getElementById('gifInputStatus');
        if (existingStatus) {
            existingStatus.remove();
        }
        
        const statusDiv = document.createElement('div');
        statusDiv.id = 'gifInputStatus';
        statusDiv.className = `text-xs mt-2 px-2 py-1 rounded ${
            type === 'disabled' ? 'bg-gray-100 text-gray-500' : 
            type === 'enabled' ? 'bg-green-100 text-green-600' :
            'bg-red-100 text-red-600'
        }`;
        statusDiv.innerHTML = `<i class="fas fa-info-circle mr-1"></i>${message}`;
        
        const gifStartList = document.getElementById('gifStartList');
        if (gifStartList && gifStartList.parentNode) {
            gifStartList.parentNode.insertBefore(statusDiv, gifStartList.nextSibling);
        }
        
        // enabled 메시지는 3초 후 자동 제거
        if (type === 'enabled') {
            setTimeout(() => {
                if (document.getElementById('gifInputStatus')) {
                    statusDiv.remove();
                }
            }, 3000);
        }
    }

    // YouTube GIF 섹션 완전 초기화
    _resetYoutubeGifSection() {
        // 상태 변수 초기화
        this.videoLoadSuccess = false;
        this.videoDuration = null;
        this.gifPlayerReady = false;
        
        // 기존 플레이어 정리
        if (this.gifPlayer) {
            try {
                this.gifPlayer.destroy();
            } catch (e) {
                console.warn('플레이어 제거 중 오류:', e);
            }
            this.gifPlayer = null;
        }
        
        // 타이머 정리
        if (this.gifTimeUpdateTimer) {
            clearInterval(this.gifTimeUpdateTimer);
            this.gifTimeUpdateTimer = null;
        }
        
        // UI 요소들 초기화
        this._disableGifTimeInputs();
        
        // 플레이어 컨테이너 숨기기 및 내용 초기화
        const playerContainer = document.getElementById('gifPlayerContainer');
        if (playerContainer) {
            playerContainer.classList.add('hidden');
            const player = document.getElementById('gifYoutubePlayer');
            if (player) {
                player.innerHTML = '';
            }
        }
        
        // 영상 길이 정보 제거
        const existingInfo = document.getElementById('videoDurationInfo');
        if (existingInfo) {
            existingInfo.remove();
        }
        
        // 시간 입력 필드들을 기본값으로 리셋
        this._resetGifTimeInputs();
        
        // "현재 시각 추가" 버튼 초기화
        const gifAddNowBtn = document.getElementById('gifAddNowBtn');
        if (gifAddNowBtn) {
            gifAddNowBtn.innerHTML = '<i class="fas fa-plus-circle mr-1"></i>현재 시각 00:00 추가';
            gifAddNowBtn.disabled = true;
        }
    }

    // GIF 시간 입력 필드들을 기본값으로 리셋
    _resetGifTimeInputs() {
        const gifStartList = document.getElementById('gifStartList');
        if (!gifStartList) return;
        
        // 기존의 모든 시간 입력 행들 제거
        const existingRows = gifStartList.querySelectorAll('.gif-time-row');
        existingRows.forEach(row => row.remove());
        
        // 기본 행 하나만 추가 (00:00:05)
        const defaultRow = document.createElement('div');
        defaultRow.className = 'gif-time-row';
        defaultRow.innerHTML = `
            <div class="flex items-center space-x-1 mb-1">
                <div class="flex items-center space-x-1">
                    <input type="number" min="0" max="23" value="0" class="form-input w-16 text-center gif-h" placeholder="시">
                    <span class="text-gray-400">:</span>
                    <input type="number" min="0" max="59" value="0" class="form-input w-16 text-center gif-m" placeholder="분">
                    <span class="text-gray-400">:</span>
                    <input type="number" min="0" max="59" value="5" class="form-input w-16 text-center gif-s" placeholder="초">
                </div>
                <button type="button" class="ml-2 px-3 py-2 text-red-600 hover:text-red-700 remove-gif-start" title="삭제">
                    <i class="fas fa-minus"></i>
                </button>
            </div>
        `;
        gifStartList.appendChild(defaultRow);
        
        // 새로 생성된 기본 행도 비활성화
        this._disableGifTimeInputs();
    }

    _extractYouTubeVideoId(url) {
        try {
            // youtu.be/<id>
            const short = url.match(/youtu\.be\/([\w-]{11})/i);
            if (short && short[1]) return short[1];
            // watch?v=<id>
            const watch = url.match(/[?&]v=([\w-]{11})/i);
            if (watch && watch[1]) return watch[1];
            // embed/<id>
            const embed = url.match(/embed\/([\w-]{11})/i);
            if (embed && embed[1]) return embed[1];
            // plain id
            if (/^[\w-]{11}$/.test(url)) return url;
        } catch (_) {}
        return null;
    }

    async _ensureYoutubeApi() {
        if (window.YT && window.YT.Player) return;
        await new Promise((resolve, reject) => {
            // 이미 로드 시도 중이면 onYouTubeIframeAPIReady 대기
            if (document.getElementById('youtube-iframe-api')) {
                const check = () => { if (window.YT && window.YT.Player) resolve(); else setTimeout(check, 100); };
                check();
                return;
            }
            const tag = document.createElement('script');
            tag.id = 'youtube-iframe-api';
            tag.src = 'https://www.youtube.com/iframe_api';
            document.head.appendChild(tag);
            const prev = window.onYouTubeIframeAPIReady;
            window.onYouTubeIframeAPIReady = () => {
                if (typeof prev === 'function') prev();
                resolve();
            };
            // 타임아웃 안전장치
            setTimeout(() => {
                if (window.YT && window.YT.Player) resolve();
            }, 5000);
        });
    }

    _initGifPlayer(videoId) {
        const containerId = 'gifYoutubePlayer';
        const container = document.getElementById(containerId);
        if (!container) return;
        // 이미 있으면 제거하고 다시 생성
        container.innerHTML = '';
        this.gifPlayerReady = false;
        this.videoDuration = null; // 영상 길이 저장
        this.gifPlayer = new window.YT.Player(containerId, {
            videoId,
            playerVars: {
                modestbranding: 1,
                rel: 0,
                playsinline: 1
            },
            events: {
                onReady: () => {
                    this.gifPlayerReady = true;
                    // 영상 길이 가져오기
                    this.videoDuration = this.gifPlayer.getDuration();
                    this._updateVideoDurationUI();
                    this._validateAllGifTimes();
                    
                    // 시간 입력 필드 활성화
                    this._enableGifTimeInputs();
                    
                    const btn = document.getElementById('gifAddNowBtn');
                    if (btn) btn.disabled = false;
                    
                    this.showAlert('영상 정보를 성공적으로 불러왔습니다!', 'success');
                },
                onError: (event) => {
                    console.error('YouTube Player Error:', event.data);
                    this.showAlert('영상을 불러오는 중 오류가 발생했습니다.', 'error');
                    this.videoLoadSuccess = false;
                    this._disableGifTimeInputs();
                    this._showGifInputStatus('영상 불러오기 실패 - 영상이 비공개이거나 존재하지 않을 수 있습니다', 'error');
                }
            }
        });
    }
    
    // 템플릿 저장
    async saveSession() {
        try {
            const stepData = this.collectStepData();
            const sessionName = prompt('템플릿 이름을 입력하세요:', 
                `템플릿 ${new Date().toLocaleString('ko-KR')}`);
            
            if (!sessionName) return;
            
            const response = await fetch('/blog/ai-writer/api/session/create', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    name: sessionName,
                    ...stepData,
                    is_completed: true
                })
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.currentSessionId = result.session.id;
                this.showAlert('템플릿이 저장되었습니다!', 'success');
                this.loadRecentSessions();
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('템플릿 저장 오류:', error);
            this.showAlert('템플릿 저장에 실패했습니다.', 'error');
        }
    }
    
    // 세션 불러오기
    async loadSession(sessionId) {
        try {
            const response = await fetch(`/blog/ai-writer/api/session/${sessionId}`);
            const result = await response.json();
            
            if (result.success) {
                this.currentSessionId = sessionId;
                this.populateForm(result.session);
                this.showAlert('템플릿이 불러와졌습니다!', 'success');
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('템플릿 불러오기 오류:', error);
            this.showAlert('템플릿 불러오기에 실패했습니다.', 'error');
        }
    }
    
    // 템플릿 삭제
    async deleteSession(sessionId) {
        if (!confirm('정말로 이 템플릿을 삭제하시겠습니까?')) {
            return;
        }
        
        try {
            const response = await fetch(`/blog/ai-writer/api/session/${sessionId}/delete`, {
                method: 'DELETE'
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showAlert('템플릿이 삭제되었습니다.', 'success');
                this.loadRecentSessions();
                
                if (this.currentSessionId === sessionId) {
                    this.currentSessionId = null;
                }
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('템플릿 삭제 오류:', error);
            this.showAlert('템플릿 삭제에 실패했습니다.', 'error');
        }
    }
    
    // 폼에 세션 데이터 채우기
    populateForm(session) {
        // 0단계 데이터
        if (session.step0_data) {
            this.setInputValue('brandingInfo', session.step0_data.branding_info);
            this._setSelectedSpecialties(session.step0_data.specialties || []);
            // 5단계 데이터가 step0_data._step5에 내장되어 저장됨
            const embeddedStep5 = session.step0_data._step5;
            if (embeddedStep5 && embeddedStep5.director_photo_path) {
                const hiddenPath = document.getElementById('directorPhotoPath');
                const previewWrap = document.getElementById('directorPhotoPreviewWrap');
                const previewImg = document.getElementById('directorPhotoPreview');
                const removeBtn = document.getElementById('removeDirectorPhotoBtn');
                if (hiddenPath) hiddenPath.value = embeddedStep5.director_photo_path;
                if (previewImg && previewWrap) {
                    previewImg.src = embeddedStep5.director_photo_path;
                    previewWrap.classList.remove('hidden');
                }
                if (removeBtn) removeBtn.classList.remove('hidden');
            }
        }
        
        // 1단계 데이터
        if (session.step1_data) {
            this.setInputValue('topic', session.step1_data.topic);
            this.setInputValue('target_audience', session.step1_data.target_audience);
            this.setInputValue('key_message', session.step1_data.key_message);
            this.setInputValue('keywords', session.step1_data.keywords);
        }
        
        // 2단계 데이터 (옵션 설정)
        if (session.step2_data) {
            this.setRadioValue('tone', session.step2_data.tone);
            this.setCheckboxValue('generateImages', session.step2_data.generate_images);
            this.setCheckboxValue('includeDisclaimer', session.step2_data.include_disclaimer);
        }
        
        // 3단계 데이터 (세부 설정)
        if (session.step3_data) {
            this.setRadioValue('length', session.step3_data.length);
            this.setInputValue('referenceStyle', session.step3_data.reference_style);
        }

        // 이전 버전에서 step5_data로 저장했을 가능성도 호환
        if (session.step5_data && session.step5_data.director_photo_path && !document.getElementById('directorPhotoPath').value) {
            const hiddenPath = document.getElementById('directorPhotoPath');
            const previewWrap = document.getElementById('directorPhotoPreviewWrap');
            const previewImg = document.getElementById('directorPhotoPreview');
            const removeBtn = document.getElementById('removeDirectorPhotoBtn');
            if (hiddenPath) hiddenPath.value = session.step5_data.director_photo_path;
            if (previewImg && previewWrap) {
                previewImg.src = session.step5_data.director_photo_path;
                previewWrap.classList.remove('hidden');
            }
            if (removeBtn) removeBtn.classList.remove('hidden');
        }
    }
    



    
    // 입력 필드 값 설정 헬퍼 함수들
    setInputValue(id, value) {
        const element = document.getElementById(id);
        if (element && value !== undefined) {
            element.value = value;
        }
    }
    
    setRadioValue(name, value) {
        const element = document.querySelector(`input[name="${name}"][value="${value}"]`);
        if (element) {
            element.checked = true;
        }
    }
    
    setCheckboxValue(id, value) {
        const element = document.getElementById(id);
        if (element && value !== undefined) {
            element.checked = value;
        }
    }
    
    // 자동 저장 설정
    setupAutoSave() {
        // 5분마다 자동 저장
        setInterval(() => {
            this.autoSave();
        }, 5 * 60 * 1000);
    }
    

    
    // 최근 세션 목록 로드
    async loadRecentSessions() {
        try {
            const response = await fetch('/blog/ai-writer/api/sessions?page=1');
            const result = await response.json();
            
            if (result.success) {
                this.displayRecentSessions(result.sessions);
            }
            
        } catch (error) {
            console.error('세션 목록 로드 오류:', error);
        }
    }
    
    // 최근 세션 목록 표시
    displayRecentSessions(sessions) {
        const container = document.getElementById('recentSessionsList');
        if (!container) return;
        
        if (sessions.length === 0) {
            container.innerHTML = '<p class="text-gray-500 text-sm">저장된 세션이 없습니다.</p>';
            return;
        }
        
        container.innerHTML = sessions.slice(0, 5).map(session => `
            <div class="flex items-center justify-between p-2 border rounded hover:bg-gray-50">
                <div class="flex-1">
                    <div class="font-medium text-sm">${session.name || '제목 없음'}</div>
                    <div class="text-xs text-gray-500">
                        ${new Date(session.updated_at).toLocaleString('ko-KR')}
                    </div>
                </div>
                <div class="flex space-x-1">
                    <button class="load-session-btn px-2 py-1 text-xs bg-blue-500 text-white rounded hover:bg-blue-600"
                            data-session-id="${session.id}">
                        불러오기
                    </button>
                    <button class="delete-session-btn px-2 py-1 text-xs bg-red-500 text-white rounded hover:bg-red-600"
                            data-session-id="${session.id}">
                        삭제
                    </button>
                </div>
            </div>
        `).join('');
    }
    
    // 상태 확인 시작
    startStatusCheck() {
        if (this.statusCheckInterval) {
            clearInterval(this.statusCheckInterval);
        }
        
        this.statusCheckInterval = setInterval(() => {
            this.checkStatus();
        }, 2000); // 2초마다 확인
    }
    
    // 상태 확인
    async checkStatus() {
        if (!this.currentTaskId) return;
        
        try {
            const response = await fetch(`/blog/ai-writer/api/status/${this.currentTaskId}`);
            const result = await response.json();
            
            if (result.success) {
                const content = result.content;
                this.updateProgress(content);
                
                if (content.status === 'completed') {
                    this.currentContentId = content.id; // 콘텐츠 ID 저장
                    this.displayResults(content);
                    this.stopStatusCheck();
                    this.showLoading(false);
                    // 완료 시점 잔여 크레딧 배지 갱신 (백엔드에서 current_user 반영됨)
                    this.updateCredits();
                    if (typeof result.remaining_credits === 'number') {
                        const aiWriterBadge = document.getElementById('aiWriterCredits');
                        if (aiWriterBadge) aiWriterBadge.textContent = result.remaining_credits;
                        const navCredits = document.getElementById('navCredits');
                        if (navCredits) navCredits.textContent = result.remaining_credits;
                        const mobileNavCredits = document.getElementById('mobileNavCredits');
                        if (mobileNavCredits) mobileNavCredits.textContent = result.remaining_credits;
                    }
                } else if (content.status === 'failed') {
                    this.showAlert(`생성 실패: ${content.error_message}`, 'error');
                    this.stopStatusCheck();
                    this.showLoading(false);
                }
            }
            
        } catch (error) {
            console.error('상태 확인 오류:', error);
        }
    }
    
    // 진행 상태 업데이트
    updateProgress(content) {
        const progressText = document.getElementById('progressText');
        const progressSteps = document.getElementById('progressSteps');
        
        if (progressText) {
            switch (content.status) {
                case 'pending':
                    progressText.textContent = '대기 중...';
                    break;
                case 'generating':
                    progressText.textContent = 'AI가 콘텐츠를 생성 중입니다...';
                    break;
                case 'completed':
                    progressText.textContent = '생성 완료!';
                    break;
                case 'failed':
                    progressText.textContent = '생성 실패';
                    break;
            }
        }
        
        // 단계별 진행 상태 표시
        if (progressSteps) {
            // 백엔드 진행 데이터 사용
            const stepsFromServer = (content.progress && content.progress.steps) || [];
            if (stepsFromServer.length > 0) {
                // 완료 인덱스/현재 인덱스 계산
                let finishedIndex = -1;
                for (let i = 0; i < stepsFromServer.length; i++) {
                    if (stepsFromServer[i].status === 'done') finishedIndex = i;
                }
                const currentIndex = stepsFromServer.findIndex(s => s.status === 'running');
                const progressIndex = currentIndex >= 0 ? currentIndex : finishedIndex;

                // 수평 스텝퍼 렌더링
                const stepperHTML = `
                <div class="w-full">
                  <div class="flex items-center w-full">
                    ${stepsFromServer.map((s, idx) => {
                        const status = s.status;
                        const isDone = status === 'done';
                        const isCurrent = status === 'running';
                        const circleClass = isDone
                            ? 'bg-green-500 text-white'
                            : isCurrent
                                ? 'bg-blue-500 text-white animate-pulse'
                                : 'bg-gray-200 text-gray-600';
                        const textClass = isDone
                            ? 'text-green-600'
                            : isCurrent
                                ? 'text-blue-600'
                                : 'text-gray-500';
                        const symbol = isDone ? '✓' : isCurrent ? '⟳' : (idx + 1);
                        const connectorClass = idx < stepsFromServer.length - 1
                            ? (idx < progressIndex ? 'bg-green-500' : 'bg-gray-200')
                            : '';
                        return `
                          <div class="flex items-center w-full">
                            <div class="flex flex-col items-center">
                              <div class="w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${circleClass}">${symbol}</div>
                              <span class="mt-2 text-xs ${textClass} truncate max-w-[120px] text-center">${s.name}</span>
                            </div>
                            ${idx < stepsFromServer.length - 1 ? `<div class="flex-1 h-0.5 mx-2 ${connectorClass}"></div>` : ''}
                          </div>
                        `;
                    }).join('')}
                  </div>
                </div>`;
                progressSteps.innerHTML = stepperHTML;
            }
        }
    }
    
    // 상태 확인 중지
    stopStatusCheck() {
        if (this.statusCheckInterval) {
            clearInterval(this.statusCheckInterval);
            this.statusCheckInterval = null;
        }
    }
    
    // 결과 표시
    displayResults(content) {
        // 제목 추천 표시
        this.displayTitles(content.titles || []);
        
        // 본문 표시 (마크다운 렌더링된 HTML 우선 사용, 이미지도 포함됨)
        this.displayContent(content.content || '', content.content_html || null);
        
        // 이미지는 이제 본문에 직접 포함되므로 별도 처리 불필요
        if (content.images && content.images.length > 0) {
            console.log(`${content.images.length}개의 이미지가 본문에 포함되었습니다.`);
        }
        
        // 복사/다운로드 버튼 표시
        this.showActionButtons();
    }
    
    // 제목 추천 표시
    displayTitles(titles) {
        const titleSuggestions = document.getElementById('titleSuggestions');
        if (!titleSuggestions) return;
        
        if (titles.length === 0) {
            titleSuggestions.innerHTML = '<p class="text-gray-500">생성된 제목이 없습니다.</p>';
            return;
        }
        
        // HTML 이스케이프 함수
        const escapeHtml = (text) => {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        };
        
        titleSuggestions.innerHTML = titles.map((title, index) => {
            // 제목을 HTML 이스케이프하여 data-title 속성에 안전하게 저장
            const escapedTitle = escapeHtml(title);
            return `
            <div class="title-suggestion" data-title="${escapedTitle}">
                <div class="flex items-center justify-between">
                    <span class="flex-1">${index + 1}. ${title}</span>
                    <div class="hidden selected-indicator ml-2">
                        <i class="fas fa-check text-orange-500"></i>
                    </div>
                </div>
            </div>
        `;
        }).join('');
        
        // 각 제목에 클릭 이벤트 직접 연결 (이벤트 위임 대신)
        titleSuggestions.querySelectorAll('.title-suggestion').forEach(titleEl => {
            titleEl.addEventListener('click', (e) => {
                e.stopPropagation();
                this.selectTitle(titleEl);
            });
        });
        
        // 첫 번째 제목 자동 선택
        const firstTitle = titleSuggestions.querySelector('.title-suggestion');
        if (firstTitle) {
            this.selectTitle(firstTitle);
        }
    }
    
    // 본문 표시
    displayContent(content, contentHtml = null) {
        const blogContent = document.getElementById('blogContent');
        if (blogContent) {
            // 마크다운이 렌더링된 HTML이 있으면 그것을 사용, 없으면 원본 텍스트 사용
            const displayHTML = contentHtml || content || '<p class="text-gray-500">생성된 본문이 없습니다.</p>';
            blogContent.innerHTML = displayHTML;

            // 본문 이미지들에 GIF 생성 버튼 주입
            this._injectGifButtonsIntoBlogContent();
        }
    }
    
    // 이미지 표시 - 이제 본문에 직접 삽입되므로 별도 처리 불필요
    displayImages(images) {
        // 이미지가 본문에 직접 삽입되므로 별도 처리하지 않음
        console.log(`이미지 ${images ? images.length : 0}개가 본문에 삽입되었습니다.`);
    }

    // 본문 이미지에 "GIF 생성" 버튼 주입
    _injectGifButtonsIntoBlogContent() {
        const blogContent = document.getElementById('blogContent');
        if (!blogContent) return;

        const images = blogContent.querySelectorAll('img');
        images.forEach((img, idx) => {
            // 중복 주입 방지
            if (img.dataset.hasGifButton === '1') return;
            img.dataset.hasGifButton = '1';

            // 이미지를 relative 포지션으로 만들기 위한 컨테이너
            if (!img.parentNode.classList.contains('relative')) {
                const wrapper = document.createElement('div');
                wrapper.className = 'relative inline-block';
                img.parentNode.insertBefore(wrapper, img);
                wrapper.appendChild(img);
            }

            // 버튼 컨테이너 생성
            const buttonContainer = document.createElement('div');
            buttonContainer.className = 'absolute top-2 right-2 flex space-x-1 z-10';

            // GIF 생성 버튼
            const gifBtn = document.createElement('button');
            gifBtn.type = 'button';
            gifBtn.className = 'bg-gradient-to-r from-orange-500 to-red-500 text-white px-2 py-1 rounded-lg shadow-lg hover:from-orange-600 hover:to-red-600 transform hover:scale-105 transition-all duration-200 backdrop-blur-sm border border-white/20';
            gifBtn.innerHTML = '<i class="fas fa-film mr-1"></i>GIF';
            gifBtn.title = 'GIF 생성 (1 크레딧 소모)';
            gifBtn.dataset.src = img.getAttribute('src') || '';
            gifBtn.style.fontSize = '11px';
            gifBtn.style.fontWeight = '600';

            buttonContainer.appendChild(gifBtn);

            // 무료 사용자인 경우 버튼 비활성 처리
            try {
                if (typeof HAS_ACTIVE_SUBSCRIPTION !== 'undefined' && !HAS_ACTIVE_SUBSCRIPTION) {
                    // disabled 사용하지 않음: 클릭 시 안내를 띄우기 위함
                    gifBtn.classList.add('opacity-50');
                    gifBtn.title = '구독자 전용 기능입니다.';
                }
            } catch (_) {}

            // GIF 생성 버튼 이벤트
            gifBtn.addEventListener('click', async () => {
                try {
                    if (typeof HAS_ACTIVE_SUBSCRIPTION !== 'undefined' && !HAS_ACTIVE_SUBSCRIPTION) {
                        this.showAlert('구독자 전용 기능입니다. 요금제를 업그레이드하세요.', 'error');
                        return;
                    }
                } catch (_) {}
                if (!this.currentContentId) {
                    this.showAlert('아직 생성된 콘텐츠 ID가 없습니다. 먼저 콘텐츠를 생성하세요.', 'error');
                    return;
                }
                const imageUrl = gifBtn.dataset.src;
                if (!imageUrl) {
                    this.showAlert('이미지 주소를 찾을 수 없습니다.', 'error');
                    return;
                }

                // 크레딧 소모 확인
                if (!confirm('GIF 생성에 1 크레딧이 소모됩니다. 계속하시겠습니까?')) {
                    return;
                }

                const originalHtml = gifBtn.innerHTML;
                gifBtn.disabled = true;
                gifBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';
                try {
                    const res = await fetch(`/blog/ai-writer/api/content/${this.currentContentId}/gif-from-image`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ image_url: imageUrl })
                    });
                    const result = await res.json();
                    if (result.success) {
                        const message = `GIF가 생성되어 이미지 목록에 추가되었습니다. (1 크레딧 사용, 잔여: ${result.remaining_credits})`;
                        this.showAlert(message, 'success');
                        // 생성된 GIF를 해당 이미지 아래에 동적으로 삽입
                        this._insertGifBelowImage(img, result.gif_url);
                    } else {
                        // 크레딧 부족이나 기타 오류 메시지 표시
                        if (result.required_credits) {
                            const errorMsg = `${result.error} (필요: ${result.required_credits}, 보유: ${result.current_credits})`;
                            this.showAlert(errorMsg, 'error');
                        } else {
                            throw new Error(result.error || 'GIF 생성 실패');
                        }
                    }
                } catch (err) {
                    console.error(err);
                    this.showAlert('GIF 생성 중 오류가 발생했습니다.', 'error');
                } finally {
                    gifBtn.disabled = false;
                    gifBtn.innerHTML = originalHtml;
                }
            });

            // 버튼 컨테이너를 이미지 컨테이너에 오버레이로 삽입
            const wrapper = img.parentNode;
            wrapper.appendChild(buttonContainer);
            
            // 호버 시 버튼 컨테이너 표시/숨김 효과
            buttonContainer.style.opacity = '0.8'; // Initial state
            buttonContainer.style.transform = 'scale(0.95)'; // Initial state
            wrapper.addEventListener('mouseenter', () => {
                buttonContainer.style.opacity = '1';
                buttonContainer.style.transform = 'scale(1)';
            });
            
            wrapper.addEventListener('mouseleave', () => {
                if (!gifBtn.disabled && !regenBtn.disabled) {
                    buttonContainer.style.opacity = '0.8';
                    buttonContainer.style.transform = 'scale(0.95)';
                }
            });
        });
    }



    // 생성된 GIF를 이미지 아래에 동적으로 삽입
    _insertGifBelowImage(originalImg, gifUrl) {
        // 중복 삽입 방지
        const existingGif = originalImg.parentNode.querySelector(`[data-gif-for="${originalImg.src}"]`);
        if (existingGif) {
            existingGif.remove();
        }

        // GIF 컨테이너 생성
        const gifContainer = document.createElement('div');
        gifContainer.className = 'gif-preview-container mt-3 p-3 bg-gray-50 rounded-lg border border-gray-200';
        gifContainer.setAttribute('data-gif-for', originalImg.src);
        
        // GIF 이미지 생성
        const gifImg = document.createElement('img');
        gifImg.src = gifUrl;
        gifImg.alt = '생성된 GIF';
        gifImg.className = 'max-w-full h-auto rounded border shadow-sm';
        gifImg.style.maxHeight = '300px';

        // 라벨과 버튼들
        const header = document.createElement('div');
        header.className = 'flex items-center justify-between mb-2';
        header.innerHTML = `
            <span class="text-sm font-medium text-gray-700">
                <i class="fas fa-film text-orange-500 mr-1"></i>
                생성된 GIF
            </span>
            <div class="flex space-x-2">
                <button class="copy-gif-url text-xs text-blue-600 hover:text-blue-800" data-gif-url="${gifUrl}" title="GIF URL 복사">
                    <i class="fas fa-link"></i>
                </button>
                <button class="download-gif text-xs text-green-600 hover:text-green-800" data-gif-url="${gifUrl}" title="GIF 다운로드">
                    <i class="fas fa-download"></i>
                </button>
                <button class="remove-gif text-xs text-red-600 hover:text-red-800" title="GIF 제거">
                    <i class="fas fa-times"></i>
                </button>
            </div>
        `;

        gifContainer.appendChild(header);
        gifContainer.appendChild(gifImg);

        // 이벤트 리스너 추가
        gifContainer.querySelector('.copy-gif-url').addEventListener('click', () => {
            // https://ssokai.kr/ 를 앞에 붙여서 전체 URL 생성
            const fullUrl = gifUrl.startsWith('http') ? gifUrl : `https://ssokai.kr${gifUrl}`;
            navigator.clipboard.writeText(fullUrl).then(() => {
                this.showAlert('GIF URL이 복사되었습니다.', 'success');
            }).catch(() => {
                this.showAlert('URL 복사에 실패했습니다.', 'error');
            });
        });

        gifContainer.querySelector('.download-gif').addEventListener('click', () => {
            const a = document.createElement('a');
            a.href = gifUrl;
            a.download = `gif_${Date.now()}.gif`;
            a.target = '_blank';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            this.showAlert('GIF 다운로드가 시작되었습니다.', 'success');
        });

        gifContainer.querySelector('.remove-gif').addEventListener('click', () => {
            if (confirm('이 GIF를 제거하시겠습니까?')) {
                gifContainer.remove();
                this.showAlert('GIF가 제거되었습니다.', 'success');
            }
        });

        // 원본 이미지 다음에 GIF 컨테이너 삽입
        const insertTarget = originalImg.parentNode;
        
        // GIF 생성 버튼 다음에 삽입
        let insertAfter = originalImg;
        while (insertAfter.nextSibling && 
               (insertAfter.nextSibling.textContent?.includes('GIF 생성') || 
                insertAfter.nextSibling.classList?.contains('inline-flex'))) {
            insertAfter = insertAfter.nextSibling;
        }
        
        if (insertAfter.nextSibling) {
            insertTarget.insertBefore(gifContainer, insertAfter.nextSibling);
        } else {
            insertTarget.appendChild(gifContainer);
        }

        // 부드러운 등장 애니메이션
        gifContainer.style.opacity = '0';
        gifContainer.style.transform = 'translateY(-10px)';
        setTimeout(() => {
            gifContainer.style.transition = 'all 0.3s ease';
            gifContainer.style.opacity = '1';
            gifContainer.style.transform = 'translateY(0)';
        }, 10);
    }
    
    // 제목 선택
    selectTitle(titleElement) {
        // 기존 선택 해제
        document.querySelectorAll('.title-suggestion').forEach(el => {
            el.classList.remove('selected');
            const indicator = el.querySelector('.selected-indicator');
            if (indicator) {
                indicator.classList.add('hidden');
            }
        });
        
        // 새로운 제목 선택
        titleElement.classList.add('selected');
        const indicator = titleElement.querySelector('.selected-indicator');
        if (indicator) {
            indicator.classList.remove('hidden');
        }
        
        // 선택된 제목 저장
        const selectedTitle = titleElement.dataset.title;
        this.selectedTitle = selectedTitle;
        
        // 시각적 피드백
        this.showTitleSelectionFeedback(titleElement);
        
        console.log('선택된 제목:', selectedTitle);
    }
    
    // 제목 선택 시각적 피드백
    showTitleSelectionFeedback(titleElement) {
        // 애니메이션 효과
        titleElement.classList.add('pulse-animation');
        setTimeout(() => {
            titleElement.classList.remove('pulse-animation');
        }, 500);
        
        // 선택된 제목을 서버에 저장 (현재 작업 중인 콘텐츠가 있는 경우)
        if (this.currentContentId && this.selectedTitle) {
            this.saveSelectedTitle(this.selectedTitle);
        } else {
            console.warn('제목 선택 저장 실패:', {
                currentContentId: this.currentContentId,
                selectedTitle: this.selectedTitle
            });
        }
        
        // 선택 완료 메시지
        this.showAlert('제목이 선택되었습니다!', 'success');
    }
    
    // 선택된 제목 저장
    async saveSelectedTitle(title) {
        if (!this.currentContentId || !title) {
            console.warn('제목 저장 실패: currentContentId 또는 title이 없습니다.', {
                currentContentId: this.currentContentId,
                title: title
            });
            return;
        }
        
        try {
            const response = await fetch(`/blog/ai-writer/api/content/${this.currentContentId}/select-title`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ title: title })
            });
            
            const result = await response.json();
            if (result.success) {
                console.log('제목 선택 저장 성공:', title);
            } else {
                console.error('제목 선택 저장 실패:', result.error);
            }
        } catch (error) {
            console.error('제목 선택 저장 오류:', error);
        }
    }
    
    // 로딩 표시/숨김
    showLoading(show) {
        const loadingSpinner = document.getElementById('loadingSpinner');
        if (loadingSpinner) {
            loadingSpinner.style.display = show ? 'block' : 'none';
        }
    }
    
    // 결과 영역 숨김
    hideResults() {
        const titleSuggestions = document.getElementById('titleSuggestions');
        const blogContent = document.getElementById('blogContent');
        
        if (titleSuggestions) {
            titleSuggestions.innerHTML = '';
        }
        
        if (blogContent) {
            blogContent.innerHTML = '';
        }
        
        this.hideActionButtons();
    }
    
    // 액션 버튼 표시
    showActionButtons() {
        const copyBtn = document.getElementById('copyBtn');
        const downloadBtn = document.getElementById('downloadBtn');
        const downloadImagesZipBtn = document.getElementById('downloadImagesZipBtn');
        
        if (copyBtn) copyBtn.classList.remove('hidden');
        if (downloadBtn) downloadBtn.classList.remove('hidden');
        if (downloadImagesZipBtn) downloadImagesZipBtn.classList.remove('hidden');
    }
    
    // 액션 버튼 숨김
    hideActionButtons() {
        const copyBtn = document.getElementById('copyBtn');
        const downloadBtn = document.getElementById('downloadBtn');
        const downloadImagesZipBtn = document.getElementById('downloadImagesZipBtn');
        
        if (copyBtn) copyBtn.classList.add('hidden');
        if (downloadBtn) downloadBtn.classList.add('hidden');
        if (downloadImagesZipBtn) downloadImagesZipBtn.classList.add('hidden');
    }
    
    // 알림 표시
    // 크레딧 업데이트 함수
    async updateCredits() {
        try {
            const response = await fetch('/api/user/credits');
            if (response.ok) {
                const data = await response.json();
                const creditsElement = document.getElementById('aiWriterCredits');
                if (creditsElement) {
                    creditsElement.textContent = data.credits || 0;
                }
            }
        } catch (error) {
            console.warn('크레딧 정보 업데이트 실패:', error);
        }
    }

    showAlert(message, type = 'info') {
        // 기존 알림 제거
        const existingAlert = document.querySelector('.alert-notification');
        if (existingAlert) {
            existingAlert.remove();
        }
        
        // 새 알림 생성
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert-notification fixed top-4 right-4 px-4 py-2 rounded shadow-lg z-50 ${
            type === 'success' ? 'bg-green-500 text-white' :
            type === 'error' ? 'bg-red-500 text-white' :
            'bg-blue-500 text-white'
        }`;
        alertDiv.textContent = message;
        
        document.body.appendChild(alertDiv);
        
        // 3초 후 자동 제거
        setTimeout(() => {
            alertDiv.remove();
        }, 3000);
    }
}

// 페이지 로드 시 초기화
document.addEventListener('DOMContentLoaded', function() {
    window.aiWriter = new AIWriter();
    
    // 기존 이벤트 리스너들도 유지
    setupExistingEventListeners();
});

// 기존 이벤트 리스너들 설정
function setupExistingEventListeners() {
    // 키워드 입력 처리
    const keywordsInput = document.getElementById('keywords');
    const keywordTags = document.getElementById('keywordTags');
    
    if (keywordsInput && keywordTags) {
        keywordsInput.addEventListener('input', function() {
            const keywords = this.value.split(/[,#\s]+/).filter(k => k.trim());
            keywordTags.innerHTML = '';
            keywords.slice(0, 5).forEach(keyword => {
                if (keyword.trim()) {
                    const tag = document.createElement('span');
                    tag.className = 'keyword-tag';
                    tag.textContent = '#' + keyword.trim();
                    keywordTags.appendChild(tag);
                }
            });
        });
    }
    
    // 복사 기능
    const copyBtn = document.getElementById('copyBtn');
    if (copyBtn) {
        copyBtn.addEventListener('click', function() {
            const blogContent = document.getElementById('blogContent');
            const textContent = blogContent.innerText;
            navigator.clipboard.writeText(textContent).then(() => {
                this.innerHTML = '<i class="fas fa-check mr-1"></i>복사됨';
                setTimeout(() => {
                    this.innerHTML = '<i class="fas fa-copy mr-1"></i>복사';
                }, 2000);
            });
        });
    }
    
    // 다운로드 기능 (이미지/GIF 경로 프리픽스 추가)
    const downloadBtn = document.getElementById('downloadBtn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', function() {
            const blogContent = document.getElementById('blogContent');
            const rawHtml = blogContent.innerHTML;

            const domain = 'https://ssokai.kr';
            const wrapper = document.createElement('div');
            wrapper.innerHTML = rawHtml;
            const isAbsolute = (url) => /^(https?:)?\/\//i.test(url);
            const needsPrefix = (url) => {
                if (!url) return false;
                if (isAbsolute(url)) return false;
                return url.startsWith('/static/') || url.startsWith('static/') || url.startsWith('/app/static/');
            };
            wrapper.querySelectorAll('img, source, video').forEach((el) => {
                const src = el.getAttribute('src');
                if (needsPrefix(src)) {
                    if (src.startsWith('/')) {
                        el.setAttribute('src', `${domain}${src}`);
                    } else {
                        el.setAttribute('src', `${domain}/${src}`);
                    }
                }
            });
            const processedHtml = wrapper.innerHTML;

            const blob = new Blob([processedHtml], { type: 'text/html' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = '블로그_글.html';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        });
    }

    // 이미지 ZIP 일괄 다운로드
    const downloadImagesZipBtn = document.getElementById('downloadImagesZipBtn');
    if (downloadImagesZipBtn) {
        downloadImagesZipBtn.addEventListener('click', async function() {
            try {
                const contentId = window.aiWriter && window.aiWriter.currentContentId;
                if (!contentId) {
                    window.aiWriter && window.aiWriter.showAlert('다운로드할 콘텐츠가 없습니다. 먼저 콘텐츠를 생성하세요.', 'error');
                    return;
                }
                downloadImagesZipBtn.disabled = true;
                const original = downloadImagesZipBtn.innerHTML;
                downloadImagesZipBtn.innerHTML = '<i class="fas fa-spinner fa-spin mr-1"></i>준비 중';

                const url = `/blog/ai-writer/api/content/${contentId}/download-images-zip`;
                const resp = await fetch(url);
                if (!resp.ok) {
                    const txt = await resp.text();
                    throw new Error(txt || '다운로드 실패');
                }
                const blob = await resp.blob();
                const dlUrl = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = dlUrl;
                a.download = `images_${contentId}.zip`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                URL.revokeObjectURL(dlUrl);
                window.aiWriter && window.aiWriter.showAlert('이미지 ZIP 다운로드가 시작되었습니다.', 'success');
            } catch (err) {
                console.error(err);
                window.aiWriter && window.aiWriter.showAlert('이미지 ZIP 다운로드 중 오류가 발생했습니다.', 'error');
            } finally {
                downloadImagesZipBtn.disabled = false;
                downloadImagesZipBtn.innerHTML = '<i class="fas fa-file-archive mr-1"></i>이미지 ZIP';
            }
        });
    }
} 
