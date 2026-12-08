document.addEventListener('DOMContentLoaded', () => {
    const scene = document.querySelector('.sf-home-scene');
    const sceneInner = document.querySelector('.sf-home-scene-inner');
    const globe = document.querySelector('.sf-home-globe');
    const actionLinks = document.querySelectorAll('.sf-home-button');
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (scene && sceneInner && !reducedMotion) {
        scene.addEventListener('pointermove', (event) => {
            if (event.pointerType === 'touch') return;

            const bounds = scene.getBoundingClientRect();
            const x = (event.clientX - bounds.left) / bounds.width - 0.5;
            const y = (event.clientY - bounds.top) / bounds.height - 0.5;
            sceneInner.style.setProperty('--sf-home-tilt-x', `${-y * 4}deg`);
            sceneInner.style.setProperty('--sf-home-tilt-y', `${x * 5}deg`);
        });

        scene.addEventListener('pointerleave', () => {
            sceneInner.style.setProperty('--sf-home-tilt-x', '0deg');
            sceneInner.style.setProperty('--sf-home-tilt-y', '0deg');
        });
    }

    if (globe && !reducedMotion) {
        actionLinks.forEach((link) => {
            link.addEventListener('click', (event) => {
                if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

                event.preventDefault();
                link.classList.add('is-pressed');
                globe.classList.add('is-pulsing');
                window.setTimeout(() => {
                    window.location.assign(link.href);
                }, 220);
            });
        });
    } else if (reducedMotion) {
        actionLinks.forEach((link) => {
            link.addEventListener('click', (event) => {
                if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

                event.preventDefault();
                window.location.assign(link.href);
            });
        });
    }
});
