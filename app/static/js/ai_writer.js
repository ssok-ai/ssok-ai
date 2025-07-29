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
        
        // 세션 저장 버튼
        const saveSessionBtn = document.getElementById('saveSessionBtn');
        if (saveSessionBtn) {
            saveSessionBtn.addEventListener('click', () => this.saveSession());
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
        
        // 입력 필드 변경 시 자동 저장 트리거
        const formInputs = document.querySelectorAll('#blogForm input, #blogForm textarea, #blogForm select');
        formInputs.forEach(input => {
            input.addEventListener('input', () => this.triggerAutoSave());
            input.addEventListener('change', () => this.triggerAutoSave());
        });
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
            // 1단계 데이터
            topic: document.getElementById('topic').value,
            target_audience: document.getElementById('target_audience').value,
            key_message: document.getElementById('key_message').value,
            keywords: document.getElementById('keywords').value,
            
            // 2단계 데이터
            strengths: Array.from(document.querySelectorAll('.strength-input'))
                .map(input => input.value)
                .filter(val => val.trim()),
            
            // 3단계 데이터
            tone: document.querySelector('input[name="tone"]:checked').value,
            generate_images: document.getElementById('generateImages').checked,
            include_disclaimer: document.getElementById('includeDisclaimer').checked,
            
            // 4단계 데이터
            length: document.querySelector('input[name="length"]:checked').value,
            reference_style: document.getElementById('referenceStyle').value
        };
    }
    
    // 폼 데이터를 단계별로 분리
    collectStepData() {
        const formData = this.collectFormData();
        
        return {
            step1_data: {
                topic: formData.topic,
                target_audience: formData.target_audience,
                key_message: formData.key_message,
                keywords: formData.keywords
            },
            step2_data: {
                strengths: formData.strengths
            },
            step3_data: {
                tone: formData.tone,
                generate_images: formData.generate_images,
                include_disclaimer: formData.include_disclaimer
            },
            step4_data: {
                length: formData.length,
                reference_style: formData.reference_style
            }
        };
    }
    
    // 세션 저장
    async saveSession() {
        try {
            const stepData = this.collectStepData();
            const sessionName = prompt('세션 이름을 입력하세요:', 
                `세션 ${new Date().toLocaleString('ko-KR')}`);
            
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
                this.showAlert('세션이 저장되었습니다!', 'success');
                this.loadRecentSessions();
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('세션 저장 오류:', error);
            this.showAlert('세션 저장에 실패했습니다.', 'error');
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
                this.showAlert('세션이 불러와졌습니다!', 'success');
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('세션 불러오기 오류:', error);
            this.showAlert('세션 불러오기에 실패했습니다.', 'error');
        }
    }
    
    // 세션 삭제
    async deleteSession(sessionId) {
        if (!confirm('정말로 이 세션을 삭제하시겠습니까?')) {
            return;
        }
        
        try {
            const response = await fetch(`/blog/ai-writer/api/session/${sessionId}/delete`, {
                method: 'DELETE'
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showAlert('세션이 삭제되었습니다.', 'success');
                this.loadRecentSessions();
                
                if (this.currentSessionId === sessionId) {
                    this.currentSessionId = null;
                }
            } else {
                throw new Error(result.error);
            }
            
        } catch (error) {
            console.error('세션 삭제 오류:', error);
            this.showAlert('세션 삭제에 실패했습니다.', 'error');
        }
    }
    
    // 폼에 세션 데이터 채우기
    populateForm(session) {
        // 1단계 데이터
        if (session.step1_data) {
            this.setInputValue('topic', session.step1_data.topic);
            this.setInputValue('target_audience', session.step1_data.target_audience);
            this.setInputValue('key_message', session.step1_data.key_message);
            this.setInputValue('keywords', session.step1_data.keywords);
        }
        
        // 2단계 데이터
        if (session.step2_data && session.step2_data.strengths) {
            this.populateStrengths(session.step2_data.strengths);
        }
        
        // 3단계 데이터
        if (session.step3_data) {
            this.setRadioValue('tone', session.step3_data.tone);
            this.setCheckboxValue('generateImages', session.step3_data.generate_images);
            this.setCheckboxValue('includeDisclaimer', session.step3_data.include_disclaimer);
        }
        
        // 4단계 데이터
        if (session.step4_data) {
            this.setRadioValue('length', session.step4_data.length);
            this.setInputValue('referenceStyle', session.step4_data.reference_style);
        }
    }
    
    // 강점 목록 채우기
    populateStrengths(strengths) {
        const strengthsList = document.getElementById('strengthsList');
        
        // 기존 강점들 제거
        strengthsList.innerHTML = '';
        
        // 새로운 강점들 추가
        strengths.forEach(strength => {
            this.addStrengthInput(strength);
        });
        
        // 최소 하나는 빈 입력 필드 유지
        if (strengths.length === 0) {
            this.addStrengthInput('');
        }
    }
    
    // 강점 입력 필드 추가
    addStrengthInput(value = '') {
        const strengthsList = document.getElementById('strengthsList');
        const newStrength = document.createElement('div');
        newStrength.className = 'flex items-center';
        newStrength.innerHTML = `
            <input type="text" class="strength-input form-input mr-2" 
                   placeholder="예: 김민준 원장님의 20년 임상 경험" value="${value}">
            <button type="button" class="remove-strength text-red-500 hover:text-red-700 px-2">
                <i class="fas fa-minus"></i>
            </button>
        `;
        
        // 삭제 버튼 이벤트
        newStrength.querySelector('.remove-strength').addEventListener('click', function() {
            newStrength.remove();
        });
        
        strengthsList.appendChild(newStrength);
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
    
    // 자동 저장 트리거
    triggerAutoSave() {
        // 기존 타이머 클리어
        if (this.autoSaveTimeout) {
            clearTimeout(this.autoSaveTimeout);
        }
        
        // 3초 후 자동 저장
        this.autoSaveTimeout = setTimeout(() => {
            this.autoSave();
        }, 3000);
    }
    
    // 자동 저장 실행
    async autoSave() {
        try {
            const stepData = this.collectStepData();
            
            // 빈 데이터는 저장하지 않음
            const hasData = Object.values(stepData).some(step => 
                Object.values(step).some(value => 
                    value && (typeof value === 'string' ? value.trim() : value)
                )
            );
            
            if (!hasData) return;
            
            const response = await fetch('/blog/ai-writer/api/session/auto-save', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    session_id: this.currentSessionId,
                    ...stepData
                })
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.currentSessionId = result.session_id;
                this.showAutoSaveIndicator();
            }
            
        } catch (error) {
            console.error('자동 저장 오류:', error);
        }
    }
    
    // 자동 저장 표시
    showAutoSaveIndicator() {
        const indicator = document.getElementById('autoSaveIndicator');
        if (indicator) {
            indicator.textContent = '자동 저장됨';
            indicator.classList.remove('hidden');
            
            setTimeout(() => {
                indicator.classList.add('hidden');
            }, 2000);
        }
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
            let steps = ['제목 생성', '본문 생성'];
            if (content.request_data?.generate_images) {
                steps.push('이미지 생성');
            }
            
            let completedSteps = 0;
            if (content.titles && content.titles.length > 0) completedSteps++;
            if (content.content) completedSteps++;
            if (!content.request_data?.generate_images || (content.images && content.images.length > 0)) {
                if (!content.request_data?.generate_images || content.status === 'completed') {
                    completedSteps++;
                }
            }
            
            progressSteps.innerHTML = steps.map((step, index) => `
                <div class="flex items-center space-x-2">
                    <div class="w-6 h-6 rounded-full flex items-center justify-center text-xs
                        ${index < completedSteps ? 'bg-green-500 text-white' : 
                          index === completedSteps && content.status === 'generating' ? 'bg-blue-500 text-white animate-pulse' : 
                          'bg-gray-300 text-gray-600'}">
                        ${index < completedSteps ? '✓' : 
                          index === completedSteps && content.status === 'generating' ? '⟳' : 
                          index + 1}
                    </div>
                    <span class="${index < completedSteps ? 'text-green-600' : 
                                  index === completedSteps && content.status === 'generating' ? 'text-blue-600' : 
                                  'text-gray-600'}">${step}</span>
                </div>
            `).join('');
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
        
        // 본문 표시
        this.displayContent(content.content || '');
        
        // 이미지 표시
        if (content.images && content.images.length > 0) {
            this.displayImages(content.images);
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
    displayContent(content) {
        const blogContent = document.getElementById('blogContent');
        if (blogContent) {
            blogContent.innerHTML = content || '<p class="text-gray-500">생성된 본문이 없습니다.</p>';
        }
    }
    
    // 이미지 표시
    displayImages(images) {
        const imageContainer = document.getElementById('imageContainer');
        const imagesSection = document.getElementById('generatedImages');
        
        if (!imageContainer || !imagesSection) return;
        
        if (images && images.length > 0) {
            imageContainer.innerHTML = images.map(imageUrl => `
                <div class="mb-4">
                    <img src="${imageUrl}" alt="생성된 이미지" class="w-full rounded-lg shadow-md">
                </div>
            `).join('');
            imagesSection.classList.remove('hidden');
        } else {
            imagesSection.classList.add('hidden');
        }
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
        const imagesSection = document.getElementById('generatedImages');
        
        if (titleSuggestions) {
            titleSuggestions.innerHTML = '';
        }
        
        if (blogContent) {
            blogContent.innerHTML = '';
        }
        
        if (imagesSection) {
            imagesSection.classList.add('hidden');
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
    
    // 강점 추가 기능
    const addStrengthBtn = document.getElementById('addStrengthBtn');
    if (addStrengthBtn) {
        addStrengthBtn.addEventListener('click', function() {
            window.aiWriter.addStrengthInput();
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