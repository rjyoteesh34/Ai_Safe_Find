// SAFE FIND Detection JavaScript

// MJPEG Stream handler
class WebcamStream {
    constructor(videoElement, resultsElement) {
        this.video = videoElement;
        this.results = resultsElement;
        this.stream = null;
        this.processing = false;
        this.detectionCount = 0;
        this.matchCount = 0;
    }
    
    async start() {
        try {
            this.stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
            });
            this.video.srcObject = this.stream;
            await this.video.play();
            this.startProcessing();
            return true;
        } catch (err) {
            console.error('Webcam error:', err);
            alert('Could not access webcam: ' + err.message);
            return false;
        }
    }
    
    stop() {
        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }
        this.processing = false;
        this.video.srcObject = null;
    }
    
    startProcessing() {
        this.processing = true;
        this.processLoop();
    }
    
    async processLoop() {
        if (!this.processing) return;
        
        if (this.video.readyState === 4) {
            try {
                const canvas = document.createElement('canvas');
                canvas.width = this.video.videoWidth;
                canvas.height = this.video.videoHeight;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(this.video, 0, 0, canvas.width, canvas.height);
                
                canvas.toBlob(async (blob) => {
                    const formData = new FormData();
                    formData.append('image', blob, 'frame.jpg');
                    
                    try {
                        const response = await fetch('/api/realtime/process-image', {
                            method: 'POST',
                            body: formData
                        });
                        
                        const data = await response.json();
                        this.updateResults(data);
                    } catch (err) {
                        console.error('Detection error:', err);
                    }
                }, 'image/jpeg', 0.8);
            } catch (err) {
                console.error('Processing error:', err);
            }
        }
        
        // Process every 500ms
        setTimeout(() => this.processLoop(), 500);
    }
    
    updateResults(data) {
        this.detectionCount += data.detections?.length || 0;
        this.matchCount += data.matches?.length || 0;
        
        let html = '';
        if (data.detections && data.detections.length > 0) {
            html += `<p>Found <strong>${data.detections.length}</strong> face(s)</p>`;
        }
        
        if (data.matches && data.matches.length > 0) {
            html += '<div class="alert alert-danger">';
            html += '<strong>POTENTIAL MATCH!</strong><br>';
            data.matches.forEach(m => {
                html += `${m.match.person_name} (${(m.match.similarity * 100).toFixed(2)}%)<br>`;
            });
            html += '</div>';
        }
        
        if (!html) {
            html = '<p class="text-muted">No faces detected yet...</p>';
        }
        
        this.results.innerHTML = html;
    }
}

// Image upload processor
class ImageProcessor {
    constructor(dropZone, fileInput, processBtn, resultsContainer) {
        this.dropZone = dropZone;
        this.fileInput = fileInput;
        this.processBtn = processBtn;
        this.results = resultsContainer;
        this.setupEventListeners();
    }
    
    setupEventListeners() {
        this.dropZone.addEventListener('click', () => this.fileInput.click());
        
        this.dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            this.dropZone.classList.add('drag-over');
        });
        
        this.dropZone.addEventListener('dragleave', () => {
            this.dropZone.classList.remove('drag-over');
        });
        
        this.dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            this.dropZone.classList.remove('drag-over');
            
            const file = e.dataTransfer.files[0];
            if (file) {
                this.processFile(file);
            }
        });
        
        this.fileInput.addEventListener('change', (e) => {
            const file = e.target.files[0];
            if (file) {
                this.processFile(file);
            }
        });
        
        if (this.processBtn) {
            this.processBtn.addEventListener('click', () => {
                const file = this.fileInput.files[0];
                if (file) {
                    this.processFile(file);
                }
            });
        }
    }
    
    async processFile(file) {
        if (!this.validateFile(file)) return;
        
        this.setLoading(true);
        
        try {
            const formData = new FormData();
            formData.append('image', file);
            
            const response = await fetch('/api/realtime/process-image', {
                method: 'POST',
                body: formData
            });
            
            const data = await response.json();
            this.displayResults(data);
        } catch (err) {
            this.displayError('Error processing image: ' + err.message);
        } finally {
            this.setLoading(false);
        }
    }
    
    validateFile(file) {
        const allowedTypes = ['image/jpeg', 'image/png', 'image/gif', 'image/webp'];
        const maxSize = 10 * 1024 * 1024; // 10MB
        
        if (!allowedTypes.includes(file.type)) {
            this.displayError('Invalid file type. Please select a JPG, PNG, or GIF image.');
            return false;
        }
        
        if (file.size > maxSize) {
            this.displayError('File is too large. Maximum size is 10MB.');
            return false;
        }
        
        return true;
    }
    
    displayResults(data) {
        let html = '';
        
        if (data.annotated_image_format) {
            html += `<h6>Detection Result</h6>`;
            html += `<img src="${data.annotated_image_format}" class="img-fluid rounded mb-3" alt="Result">`;
        }
        
        if (data.detections && data.detections.length > 0) {
            html += `<p><strong>Found ${data.detections.length} face(s)</strong></p>`;
        }
        
        if (data.matches && data.matches.length > 0) {
            html += '<div class="alert alert-danger">';
            html += '<strong>⚠ ALERT - POTENTIAL MATCH!</strong>';
            data.matches.forEach(m => {
                html += `<br>${m.match.person_name} (${(m.match.similarity * 100).toFixed(2)}% similarity)`;
            });
            html += '</div>';
        } else {
            html += '<p class="text-muted">No matches found in database.</p>';
        }
        
        this.results.innerHTML = html;
        this.results.style.display = 'block';
    }
    
    displayError(message) {
        this.results.innerHTML = `<div class="alert alert-danger">${message}</div>`;
        this.results.style.display = 'block';
    }
    
    setLoading(loading) {
        if (this.processBtn) {
            this.processBtn.disabled = loading;
            this.processBtn.textContent = loading ? 'Processing...' : 'Process Image';
        }
    }
}

// Initialize detection components
document.addEventListener('DOMContentLoaded', function() {
    // Initialize webcam stream if elements exist
    const video = document.getElementById('webcam-video');
    const results = document.getElementById('live-results');
    const startBtn = document.getElementById('start-webcam');
    const stopBtn = document.getElementById('stop-webcam');
    
    let webcam = null;
    
    if (video && results && startBtn) {
        startBtn.addEventListener('click', async () => {
            webcam = new WebcamStream(video, results);
            const started = await webcam.start();
            
            if (started) {
                startBtn.disabled = true;
                stopBtn.disabled = false;
                results.innerHTML = '<p class="text-success">Webcam started. Detecting faces...</p>';
            }
        });
        
        if (stopBtn) {
            stopBtn.addEventListener('click', () => {
                if (webcam) {
                    webcam.stop();
                }
                startBtn.disabled = false;
                stopBtn.disabled = true;
                results.innerHTML = '<p class="text-muted">Webcam stopped.</p>';
            });
        }
    }
    
    // Initialize image processor
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('image-input');
    const processBtn = document.getElementById('process-image');
    const resultsContainer = document.getElementById('image-results');
    
    if (dropZone && fileInput && processBtn && resultsContainer) {
        new ImageProcessor(dropZone, fileInput, processBtn, resultsContainer);
    }
});
