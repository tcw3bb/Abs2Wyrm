class MappingManager {
    constructor() {
        this.currentUserId = null;
        this.mappings = [];
        this.unmatchedBooks = [];
        this.init();
    }

    async init() {
        await this.loadUsers();
    }

    escapeHtml(text) {
        if (text === null || text === undefined) return '';
        const div = document.createElement('div');
        div.textContent = String(text);
        return div.innerHTML;
    }

    async loadUsers() {
        try {
            const response = await fetch('/api/users');
            const data = await response.json();
            this.renderUserSelector(data.users);
        } catch (error) {
            this.showError('Failed to load users: ' + error.message);
        }
    }

    renderUserSelector(users) {
        const container = document.getElementById('user-selector');
        if (!container) return;

        // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
        container.innerHTML = users.map(user => `
            <button class="user-btn ${this.currentUserId === user.id ? 'active' : ''}"
                    data-user-id="${this.escapeHtml(user.id)}">
                <span class="user-id">#${this.escapeHtml(user.id)}</span> ${this.escapeHtml(user.username)}
            </button>
        `).join('');

        // Add event listeners instead of inline onclick
        container.querySelectorAll('.user-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const userId = parseInt(btn.dataset.userId);
                this.selectUser(userId);
            });
        });

        if (users.length > 0 && !this.currentUserId) {
            this.selectUser(users[0].id);
        }
    }

    async selectUser(userId) {
        this.currentUserId = userId;
        this.loadMappings();
        this.loadUnmatchedBooks();
        this.loadStats();

        document.querySelectorAll('.user-btn').forEach(btn => {
            btn.classList.toggle('active', btn.textContent.includes(userId));
        });
    }

    async loadMappings() {
        if (!this.currentUserId) return;

        try {
            const response = await fetch(`/api/users/${this.currentUserId}/mappings`);
            const data = await response.json();
            this.mappings = data.mappings;
            this.renderMappings();
        } catch (error) {
            this.showError('Failed to load mappings: ' + error.message);
        }
    }

    renderMappings() {
        const container = document.getElementById('mappings-list');
        if (!container) return;

        if (this.mappings.length === 0) {
            container.innerHTML = `
                <div class="empty-state">
                    <h3>No Mappings Found</h3>
                    <p>Create a manual mapping below to sync audiobooks to BookWyrm.</p>
                </div>
            `;
            return;
        }

        // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
        container.innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>ABS Book ID</th>
                        <th>BookWyrm ID</th>
                        <th>Confidence</th>
                        <th>Type</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    ${this.mappings.map(mapping => `
                        <tr>
                            <td><code>${this.escapeHtml(mapping.abs_library_item_id)}</code></td>
                            <td>${this.escapeHtml(mapping.bookwyrm_book_id)}</td>
                            <td>${this.renderConfidence(mapping.confidence_score)}</td>
                            <td>${mapping.is_manual ? '<span class="badge badge-info">Manual</span>' : '<span class="badge badge-success">Auto</span>'}</td>
                            <td>
                                <button class="btn btn-danger delete-mapping-btn" data-mapping-id="${this.escapeHtml(mapping.id)}">Delete</button>
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        `;

        // Add event listeners for delete buttons
        container.querySelectorAll('.delete-mapping-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const mappingId = parseInt(btn.dataset.mappingId);
                this.deleteMapping(mappingId);
            });
        });
    }

    renderConfidence(score) {
        if (score >= 0.95) return `<span class="badge badge-success">${(score * 100).toFixed(0)}%</span>`;
        if (score >= 0.80) return `<span class="badge badge-warning">${(score * 100).toFixed(0)}%</span>`;
        return `<span class="badge badge-danger">${(score * 100).toFixed(0)}%</span>`;
    }

    async loadUnmatchedBooks() {
        if (!this.currentUserId) return;

        try {
            const response = await fetch(`/api/users/${this.currentUserId}/unmatched-books`);
            const data = await response.json();
            this.unmatchedBooks = data.unmatched_books;
            this.renderUnmatchedBooks();
        } catch (error) {
            document.getElementById('unmatched-books-list').innerHTML = `
                <div class="alert alert-warning">
                    Unable to load unmatched books. Make sure Audiobookshelf is configured.
                </div>
            `;
        }
    }

    renderUnmatchedBooks() {
        const container = document.getElementById('unmatched-books-list');
        if (!container) return;

        if (this.unmatchedBooks.length === 0) {
            container.innerHTML = `
                <div class="empty-state">
                    <h3>All Books Matched!</h3>
                    <p>No unmatched books found. Good job!</p>
                </div>
            `;
            return;
        }

        // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
        container.innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>Title</th>
                        <th>Author</th>
                        <th>ISBN</th>
                        <th>Action</th>
                    </tr>
                </thead>
                <tbody>
                    ${this.unmatchedBooks.map(book => `
                        <tr>
                            <td>${this.escapeHtml(book.title)}</td>
                            <td>${this.escapeHtml(book.author || 'Unknown')}</td>
                            <td>${this.escapeHtml(book.isbn || 'N/A')}</td>
                            <td>
                                <button class="btn btn-primary search-bw-btn"
                                        data-title="${this.escapeHtml(book.title)}"
                                        data-author="${this.escapeHtml(book.author || '')}"
                                        data-isbn="${this.escapeHtml(book.isbn || '')}">
                                    Search
                                </button>
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        `;

        // Add event listeners for search buttons
        container.querySelectorAll('.search-bw-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const title = btn.dataset.title;
                const author = btn.dataset.author;
                const isbn = btn.dataset.isbn;
                this.searchBookwyrm(title, author, isbn);
            });
        });
    }

    async loadStats() {
        if (!this.currentUserId) return;

        const totalMappings = this.mappings.length;
        const manualMappings = this.mappings.filter(m => m.is_manual).length;
        const autoMappings = totalMappings - manualMappings;

        document.getElementById('stat-total').textContent = totalMappings;
        document.getElementById('stat-manual').textContent = manualMappings;
        document.getElementById('stat-auto').textContent = autoMappings;
        document.getElementById('stat-unmatched').textContent = this.unmatchedBooks.length;
    }

    async searchBookwyrm(title, author, isbn) {
        const modal = document.getElementById('search-modal');
        const resultsContainer = document.getElementById('search-results');

        const searchTitleElement = document.getElementById('search-title');
        searchTitleElement.textContent = title;
        document.getElementById('selected-abs-id').value = '';
        resultsContainer.innerHTML = '<div class="loading"><div class="spinner"></div>Searching BookWyrm...</div>';

        modal.classList.add('active');

        try {
            const response = await fetch(`/api/users/${this.currentUserId}/search-bookwyrm`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ title, author, isbn })
            });

            if (!response.ok) throw new Error('Search failed');

            const data = await response.json();
            this.renderSearchResults(data.results, title);
        } catch (error) {
            // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
            resultsContainer.innerHTML = `
                <div class="alert alert-error">
                    Search failed: ${this.escapeHtml(error.message)}
                </div>
            `;
        }
    }

    renderSearchResults(results, absTitle) {
        const container = document.getElementById('search-results');
        const absIdInput = document.getElementById('selected-abs-id');

        if (results.length === 0) {
            container.innerHTML = `
                <div class="empty-state">
                    <h3>No Results</h3>
                    <p>No matching books found on BookWyrm.</p>
                </div>
            `;
            return;
        }

        // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
        container.innerHTML = results.map(result => `
            <div class="search-result-item" data-book-id="${this.escapeHtml(result.id)}">
                <div>
                    <strong>${this.escapeHtml(result.title)}</strong><br>
                    <small>${this.escapeHtml(result.author)}${result.year ? ` (${this.escapeHtml(result.year)})` : ''}</small>
                </div>
                <span class="badge badge-success">${this.escapeHtml((result.confidence * 100).toFixed(0))}%</span>
            </div>
        `).join('');

        // Add event listeners for search result items
        container.querySelectorAll('.search-result-item').forEach(item => {
            item.addEventListener('click', () => {
                const bookId = item.dataset.bookId;
                this.selectSearchResult(item, bookId);
            });
        });
    }

    selectSearchResult(element, bookId) {
        document.querySelectorAll('.search-result-item').forEach(el => el.classList.remove('selected'));
        element.classList.add('selected');
        document.getElementById('selected-bw-id').value = bookId;
    }

    closeSearchModal() {
        document.getElementById('search-modal').classList.remove('active');
    }

    async createMapping() {
        if (!this.currentUserId) {
            this.showError('Please select a user first');
            return;
        }

        const absId = document.getElementById('abs-book-id').value.trim();
        const bwId = document.getElementById('bookwyrm-book-id').value.trim();
        const confidence = parseFloat(document.getElementById('confidence-score').value) || 1.0;

        if (!absId || !bwId) {
            this.showError('Please fill in all required fields');
            return;
        }

        try {
            const response = await fetch(`/api/users/${this.currentUserId}/mappings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    abs_library_item_id: absId,
                    bookwyrm_book_id: bwId,
                    confidence_score: confidence,
                    is_manual: true
                })
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || 'Failed to create mapping');
            }

            this.showSuccess('Mapping created successfully!');
            document.getElementById('abs-book-id').value = '';
            document.getElementById('bookwyrm-book-id').value = '';
            document.getElementById('confidence-score').value = '1.0';

            this.loadMappings();
            this.loadStats();
        } catch (error) {
            this.showError('Failed to create mapping: ' + error.message);
        }
    }

    async deleteMapping(mappingId) {
        if (!confirm('Are you sure you want to delete this mapping?')) return;

        try {
            const response = await fetch(`/api/users/${this.currentUserId}/mappings/${mappingId}`, {
                method: 'DELETE'
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || 'Failed to delete mapping');
            }

            this.showSuccess('Mapping deleted successfully!');
            this.loadMappings();
            this.loadStats();
        } catch (error) {
            this.showError('Failed to delete mapping: ' + error.message);
        }
    }

    applySelectedBook() {
        const bwId = document.getElementById('selected-bw-id').value;
        const absId = document.getElementById('selected-abs-id').value ||
                      document.querySelector('.search-result-item.selected')?.dataset.absId;

        if (!bwId) {
            this.showError('Please select a BookWyrm book');
            return;
        }

        document.getElementById('bookwyrm-book-id').value = bwId;
        if (absId) {
            document.getElementById('abs-book-id').value = absId;
        }

        this.closeSearchModal();
    }

    showSuccess(message) {
        this.showAlert(message, 'success');
    }

    showError(message) {
        this.showAlert(message, 'error');
    }

    showAlert(message, type) {
        const container = document.getElementById('alerts');
        const alert = document.createElement('div');
        alert.className = `alert alert-${type}`;
        alert.textContent = message;
        container.appendChild(alert);

        setTimeout(() => alert.remove(), 5000);
    }
}

let manager;

document.addEventListener('DOMContentLoaded', () => {
    manager = new MappingManager();
});
