// SAFE FIND Main JavaScript

// AJAX helper function
function ajax(url, options = {}) {
    const defaults = {
        headers: {
            'Content-Type': 'application/json',
        },
        credentials: 'same-origin',
    };
    
    const config = { ...defaults, ...options };
    
    return fetch(url, config).then(response => {
        if (!response.ok) {
            return response.json().then(err => {
                throw err;
            });
        }
        return response.json();
    });
}

// Confirmation dialog
function confirmDialog(message) {
    return new Promise((resolve) => {
        if (confirm(message)) {
            resolve(true);
        } else {
            resolve(false);
        }
    });
}

// Show notification
function showNotification(message, type = 'info', duration = 5000) {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `alert alert-${type} alert-dismissible fade show`;
    notification.style.position = 'fixed';
    notification.style.top = '20px';
    notification.style.right = '20px';
    notification.style.zIndex = '1050';
    notification.style.maxWidth = '400px';
    notification.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    document.body.appendChild(notification);
    
    // Auto-remove
    setTimeout(() => {
        if (notification.parentNode) {
            notification.parentNode.removeChild(notification);
        }
    }, duration);
}

// Form validation
function validateForm(formId) {
    const form = document.getElementById(formId);
    const requiredFields = form.querySelectorAll('[required]');
    let isValid = true;
    
    requiredFields.forEach(field => {
        if (!field.value.trim()) {
            field.classList.add('is-invalid');
            isValid = false;
        } else {
            field.classList.remove('is-invalid');
            field.classList.add('is-valid');
        }
    });
    
    return isValid;
}

// File upload with preview
function setupFileUpload(inputId, previewId) {
    const input = document.getElementById(inputId);
    const preview = document.getElementById(previewId);
    const format = input.dataset.format || 'image';
    
    if (!input || !preview) return;
    
    input.addEventListener('change', function() {
        const file = this.files[0];
        if (!file) return;
        
        // Validate file type
        const allowedTypes = {
            image: ['image/jpeg', 'image/png', 'image/gif', 'image/webp'],
            video: ['video/mp4', 'video/avi', 'video/mov', 'video/webm']
        };
        
        if (!allowedTypes[format].includes(file.type)) {
            showNotification('Invalid file type. Please select a valid file.', 'danger');
            this.value = '';
            return;
        }
        
        // Preview image
        if (format === 'image') {
            const reader = new FileReader();
            reader.onload = function(e) {
                preview.innerHTML = `<img src="${e.target.result}" class="img-fluid rounded" style="max-height: 300px;">`;
            };
            reader.readAsDataURL(file);
        }
    });
}

// Format date for display
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleString();
}

// Format number with commas
function formatNumber(num) {
    return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

// Debounce function
function debounce(func, wait, immediate) {
    let timeout;
    return function() {
        const context = this, args = arguments;
        if (immediate && !timeout) func.apply(context, args);
        clearTimeout(timeout);
        timeout = setTimeout(function() {
            if (!immediate) func.apply(context, args);
            timeout = null;
        }, wait);
    };
}

// Initialize components when DOM is ready
document.addEventListener('DOMContentLoaded', function() {
    // Auto-submit forms with success messages
    const flashMessages = document.querySelector('.alert');
    if (flashMessages) {
        setTimeout(() => {
            flashMessages.classList.add('fade');
        }, 3000);
    }
    
    // Setup file uploads
    document.querySelectorAll('[data-format]').forEach(input => {
        const previewId = input.dataset.preview;
        if (previewId) {
            setupFileUpload(input.id, previewId);
        }
    });
    
    // Add live search
    document.querySelectorAll('.live-search').forEach(input => {
        const delay = parseInt(input.dataset.delay) || 300;
        input.addEventListener('input', debounce(function() {
            // Trigger search event
            const event = new Event('search');
            this.dispatchEvent(event);
        }, delay));
    });
});

// Export functions for global use
window.ajax = ajax;
window.confirmDialog = confirmDialog;
window.showNotification = showNotification;
window.validateForm = validateForm;
window.formatDate = formatDate;
window.formatNumber = formatNumber;
