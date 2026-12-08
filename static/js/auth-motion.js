document.addEventListener('DOMContentLoaded', () => {
    const scene = document.querySelector('.sf-auth-scene');
    const orb = document.querySelector('.sf-auth-orb');
    const button = document.querySelector('.sf-auth-button');
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (scene && orb && !reducedMotion) {
        scene.addEventListener('pointermove', (event) => {
            if (event.pointerType === 'touch') return;

            const bounds = scene.getBoundingClientRect();
            const x = (event.clientX - bounds.left) / bounds.width - 0.5;
            const y = (event.clientY - bounds.top) / bounds.height - 0.5;
            orb.style.setProperty('--sf-tilt-x', `${-12 - y * 10}deg`);
            orb.style.setProperty('--sf-tilt-y', `${-22 + x * 14}deg`);
        });

        scene.addEventListener('pointerleave', () => {
            orb.style.setProperty('--sf-tilt-x', '-12deg');
            orb.style.setProperty('--sf-tilt-y', '-22deg');
        });
    }

    if (button) {
        button.addEventListener('click', () => {
            button.classList.add('is-pressed');
            window.setTimeout(() => button.classList.remove('is-pressed'), 180);

            if (orb && !reducedMotion) {
                orb.classList.add('is-tapped');
                window.setTimeout(() => orb.classList.remove('is-tapped'), 420);
            }
        });
    }
});
