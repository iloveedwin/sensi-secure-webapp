// Mobile Navigation Script

// Global function for inline onclick (CSP compliant)
function toggleMobileNav() {
  const navLinks = document.getElementById('navLinks');
  const navToggle = document.querySelector('.nav-toggle');
  
  if (navLinks && navToggle) {
    if (navLinks.classList.contains('active')) {
      navLinks.classList.remove('active');
      navToggle.textContent = '☰';
      console.log('Navigation closed via inline onclick');
    } else {
      navLinks.classList.add('active');
      navToggle.textContent = '✕';
      console.log('Navigation opened via inline onclick');
    }
  }
}

// Wait for DOM to be fully loaded
document.addEventListener('DOMContentLoaded', function() {
  const navLinks = document.getElementById('navLinks');
  const navToggle = document.querySelector('.nav-toggle');
  
  // Toggle navigation function
  function toggleNav() {
    console.log('Toggle nav clicked!'); // Debug log
    
    if (navLinks.classList.contains('active')) {
      navLinks.classList.remove('active');
      navToggle.textContent = '☰';
      console.log('Navigation closed'); // Debug log
    } else {
      navLinks.classList.add('active');
      navToggle.textContent = '✕';
      console.log('Navigation opened'); // Debug log
    }
  }
  
  // Add click event to toggle button
  if (navToggle) {
    navToggle.addEventListener('click', function(event) {
      event.preventDefault();
      event.stopPropagation();
      console.log('Toggle button clicked'); // Debug log
      toggleNav();
    });
    
    // Also add touch events for mobile devices
    navToggle.addEventListener('touchstart', function(event) {
      event.preventDefault();
      console.log('Toggle button touched'); // Debug log
      toggleNav();
    });
  }
  
  // Close mobile nav when clicking outside
  document.addEventListener('click', function(event) {
    if (!navToggle.contains(event.target) && navLinks.classList.contains('active')) {
      navLinks.classList.remove('active');
      navToggle.textContent = '☰';
      console.log('Navigation closed by outside click'); // Debug log
    }
  });
  
  // Close mobile nav when clicking a link
  document.querySelectorAll('.nav-links a').forEach(link => {
    link.addEventListener('click', () => {
      navLinks.classList.remove('active');
      navToggle.textContent = '☰';
      console.log('Navigation closed by link click'); // Debug log
    });
  });
  
  // Close mobile nav when pressing Escape key
  document.addEventListener('keydown', function(event) {
    if (event.key === 'Escape' && navLinks.classList.contains('active')) {
      navLinks.classList.remove('active');
      navToggle.textContent = '☰';
      console.log('Navigation closed by Escape key'); // Debug log
    }
  });
  
  // Debug: Log that script is loaded
  console.log('Mobile navigation script loaded successfully');
  console.log('Nav toggle element:', navToggle);
  console.log('Nav links element:', navLinks);
  
  // Fallback: If toggle button exists but no event listeners work, try inline onclick
  if (navToggle && !navToggle.onclick) {
    navToggle.onclick = toggleNav;
    console.log('Fallback onclick added to toggle button');
  }
});
