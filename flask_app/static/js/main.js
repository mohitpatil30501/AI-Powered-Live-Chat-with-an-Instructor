$(document).ready(function() {

    // --- Settings Page Logic ---
    $('#settings-form').on('submit', function(e) {
        e.preventDefault();
        const apiKey = $('#gemini-api-key').val();
        $.ajax({
            url: '/api/settings',
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({ api_key: apiKey }),
            success: function(response) {
                $('#settings-alert').html('<div class="alert alert-success">Settings saved!</div>').fadeIn().delay(3000).fadeOut();
            },
            error: function() {
                $('#settings-alert').html('<div class="alert alert-danger">Failed to save settings.</div>').fadeIn().delay(3000).fadeOut();
            }
        });
    });

    // --- Resources Page Logic ---
    $('#resource-form').on('submit', function(e) {
        e.preventDefault();
        const title = $('#video-title').val();
        const url = $('#video-url').val();
        $.ajax({
            url: '/api/resources',
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({ title: title, url: url }),
            success: function(response) {
                $('#resource-alert').html(`<div class="alert alert-success">${response.message}</div>`).fadeIn().delay(4000).fadeOut();
                setTimeout(() => { location.reload(); }, 1000);
            },
            error: function(xhr) {
                const errorMsg = xhr.responseJSON ? xhr.responseJSON.error : "An unknown error occurred.";
                $('#resource-alert').html(`<div class="alert alert-danger">${errorMsg}</div>`).fadeIn().delay(4000).fadeOut();
            }
        });
    });

    // --- Retry Button Logic ---
    $('#resource-table-body').on('click', '.retry-btn', function() {
        const button = $(this);
        const resourceId = button.data('id');
        const row = $(`#resource-${resourceId}`);
        const statusCell = row.find('.status-cell');
        const actionCell = row.find('.action-cell');

        statusCell.html('<span class="badge bg-warning text-dark">Retrying...</span>');
        actionCell.html('');

        $.ajax({
            url: `/api/resources/retry/${resourceId}`,
            type: 'POST',
            success: function(response) {
                console.log(response.message);
                setTimeout(() => { location.reload(); }, 5000);
            },
            error: function(xhr) {
                const errorMsg = xhr.responseJSON ? xhr.responseJSON.error : "An error occurred.";
                statusCell.html(`<span class="badge bg-danger">Failed: ${errorMsg}</span>`);
            }
        });
    });

    // --- Chat Page Logic ---
    $('#chat-form').on('submit', function(e) {
        e.preventDefault();
        const question = $('#user-question').val();
        if (question.trim() === "") return;

        $('#chat-window').append(
            `<div class="d-flex flex-row justify-content-end mb-3"><div class="p-3 me-3 border" style="border-radius: 15px; background-color: #e3f2fd;"><p class="small mb-0">${question}</p></div></div>`
        );
        $('#user-question').val('');
        $('#chat-window').append('<div id="typing-indicator" class="d-flex justify-content-start mb-3"><p class="small p-3 ms-3"><i>AI is thinking...</i></p></div>');
        $('#chat-window').scrollTop($('#chat-window')[0].scrollHeight);

        $.ajax({
            url: '/api/chat',
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({ question: question }),
            success: function(response) {
                const formattedAnswer = response.answer
                    .replace(/</g, "&lt;")
                    .replace(/>/g, "&gt;")
                    .replace(/\n/g, '<br>')
                    .replace(/\[(.*?)\]\((.*?)\)/g, '<a href="$2" target="_blank">$1</a>');

                $('#chat-window').append(
                    `<div class="d-flex flex-row justify-content-start mb-3"><div class="p-3 ms-3" style="border-radius: 15px; background-color: #f0f0f0;"><p class="small mb-0">${formattedAnswer}</p></div></div>`
                );
            },
            error: function(xhr) {
                 const errorMsg = xhr.responseJSON ? xhr.responseJSON.error : "An error occurred.";
                 $('#chat-window').append(
                    `<div class="d-flex flex-row justify-content-start mb-3"><div class="p-3 ms-3 bg-danger text-white" style="border-radius: 15px;"><p class="small mb-0">Error: ${errorMsg}</p></div></div>`
                );
            },
            complete: function() {
                $('#typing-indicator').remove();
                $('#chat-window').scrollTop($('#chat-window')[0].scrollHeight);
            }
        });
    });
});