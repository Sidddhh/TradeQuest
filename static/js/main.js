// Profile page JS enhancements if present
(function(){
  const profileForm = document.getElementById('profile-form');
  if (!profileForm) return;

  const deleteBtn = document.getElementById('delete-btn');
  if (deleteBtn) {
    deleteBtn.addEventListener('click', async function(){
      const ok = confirm('Delete your account permanently?');
      if (!ok) return;
      try {
        const res = await fetch('/api/profile/delete', { method: 'POST' });
        const data = await res.json();
        if (data.redirect) {
          window.location.href = data.redirect;
        } else {
          window.location.href = '/';
        }
      } catch (e) {
        alert('Failed to delete account');
      }
    });
  }
})();


