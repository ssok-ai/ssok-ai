/**
 * AI 작성기 프론트엔드 로직
 */

class AIWriter {
    constructor() {
        this.currentSessionId = null;
        this.currentTaskId = null;
        this.statusCheckInterval = null;
        this.autoSaveTimeout = null;
        
        this.init();
    }
    
    init() {
        this.bindEvents();
        this.loadRecentSessions();
        this.setupAutoSave();
    }
    
    bindEvents() {
        // 폼 제출 이벤트
        const blogForm = document.getElementById('blogForm');
        if (blogForm) {
            blogForm.addEventListener('submit', (e) => this.handleFormSubmit(e));
        }
        
        // 템플릿 저장 버튼
        const saveTemplateBtn = document.getElementById('saveTemplateBtn');
        if (saveTemplateBtn) {
            saveTemplateBtn.addEventListener('click', () => this.saveSession());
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
            
            if (e.target.classList.contains('title-suggestion')) {
                this.selectTitle(e.target);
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
    }
    
    // 폼 제출 처리
    async handleFormSubmit(e) {
        e.preventDefault();
        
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
    
    // 폼 데이터 수집
    collectFormData() {
        return {
            // 0단계 데이터
            branding_info: document.getElementById('brandingInfo').value,
            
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

            // 4단계 데이터 (유튜브 → GIF)
            youtube_url_for_gif: (document.getElementById('gifYoutubeUrl')?.value || '').trim(),
            youtube_start_at: (document.getElementById('gifStartAt')?.value || '').trim()
        };
    }
    
    // 폼 데이터를 단계별로 분리
    collectStepData() {
        const formData = this.collectFormData();
        
        return {
            step0_data: {
                branding_info: formData.branding_info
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
            }
        };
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
        
        titleSuggestions.innerHTML = titles.map((title, index) => `
            <div class="title-suggestion" data-title="${title}">
                <div class="flex items-center justify-between">
                    <span class="flex-1">${index + 1}. ${title}</span>
                    <div class="hidden selected-indicator ml-2">
                        <i class="fas fa-check text-orange-500"></i>
                    </div>
                </div>
            </div>
        `).join('');
        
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
        }
    }
    
    // 이미지 표시 - 이제 본문에 직접 삽입되므로 별도 처리 불필요
    displayImages(images) {
        // 이미지가 본문에 직접 삽입되므로 별도 처리하지 않음
        console.log(`이미지 ${images ? images.length : 0}개가 본문에 삽입되었습니다.`);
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
        if (this.currentContentId) {
            this.saveSelectedTitle(this.selectedTitle);
        }
        
        // 선택 완료 메시지
        this.showAlert('제목이 선택되었습니다!', 'success');
    }
    
    // 선택된 제목 저장
    async saveSelectedTitle(title) {
        if (!this.currentContentId || !title) return;
        
        try {
            const response = await fetch(`/blog/ai-writer/api/content/${this.currentContentId}/select-title`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ title })
            });
            
            const result = await response.json();
            if (!result.success) {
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
        
        if (copyBtn) copyBtn.classList.remove('hidden');
        if (downloadBtn) downloadBtn.classList.remove('hidden');
    }
    
    // 액션 버튼 숨김
    hideActionButtons() {
        const copyBtn = document.getElementById('copyBtn');
        const downloadBtn = document.getElementById('downloadBtn');
        
        if (copyBtn) copyBtn.classList.add('hidden');
        if (downloadBtn) downloadBtn.classList.add('hidden');
    }
    
    // 알림 표시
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
    
    // 다운로드 기능
    const downloadBtn = document.getElementById('downloadBtn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', function() {
            const blogContent = document.getElementById('blogContent');
            const content = blogContent.innerHTML;
            const blob = new Blob([content], { type: 'text/html' });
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
} 