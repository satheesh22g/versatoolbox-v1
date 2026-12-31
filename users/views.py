from django.contrib import messages
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.decorators.http import require_http_methods, require_POST
from django.utils.decorators import method_decorator

from .forms import CustomUserCreationForm
from .models import CustomUser, ErrorReport, Feedback
from .google_auth import google_recent
from allauth.socialaccount.models import SocialAccount


@require_http_methods(['GET', 'POST'])
def user_login(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        if settings.GOOGLE_ONLY_SIGN_IN:
            return HttpResponseNotAllowed(['GET'])
        user = authenticate(
            request,
            username=request.POST.get('username'),
            password=request.POST.get('password'),
        )
        if user is not None:
            login(request, user)
            messages.success(request, 'Login successful!')
            return redirect('dashboard')
        messages.error(request, 'Invalid login credentials!')
        return render(request, 'login.html', {'error': 'Invalid login credentials'}, status=400)

    return render(request, 'login.html')


def admin_login(request):
    from django.contrib import admin

    if settings.GOOGLE_ONLY_SIGN_IN:
        return redirect('login')
    return admin.site.login(request)


@require_POST
def user_logout(request: HttpRequest) -> HttpResponse:
    logout(request)
    messages.warning(request, 'Logged out successfully!')
    return redirect('login')


@method_decorator(login_required, name='dispatch')
class ProfileView(View):
    template_name = 'profile.html'

    def get(self, request: HttpRequest) -> HttpResponse:
        account = None
        if settings.GOOGLE_OAUTH_ENABLED:
            account = SocialAccount.objects.filter(user=request.user, provider='google').first()
        return render(request, self.template_name, {'user': request.user, 'google_account': account})


@user_passes_test(lambda user: user.is_superuser)
@require_http_methods(['GET', 'POST'])
def admin_user_management(request: HttpRequest) -> HttpResponse:
    creation_form = CustomUserCreationForm()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_user':
            if settings.GOOGLE_ONLY_SIGN_IN:
                return HttpResponse(status=403)
            creation_form = CustomUserCreationForm(request.POST)
            if creation_form.is_valid():
                creation_form.save()
                messages.success(request, 'User created successfully!')
                return redirect('admin_user_management')
            messages.error(request, 'Correct the user details and password errors.')

        elif action == 'delete':
            user = get_object_or_404(CustomUser, pk=request.POST.get('user_id'))
            if user.pk == request.user.pk:
                messages.error(request, 'You cannot delete your own account here.')
            else:
                user.delete()
                messages.success(request, 'User deleted successfully!')
            return redirect('admin_user_management')

        elif action == 'reset_password':
            if settings.GOOGLE_ONLY_SIGN_IN:
                return HttpResponse(status=403)
            user = get_object_or_404(CustomUser, pk=request.POST.get('user_id'))
            form = SetPasswordForm(user, request.POST)
            if form.is_valid():
                form.save()
                messages.success(request, 'Password reset successfully!')
            else:
                messages.error(request, 'The new password did not meet the password policy.')
            return redirect('admin_user_management')

        else:
            messages.error(request, 'Unknown user management action.')

    return render(
        request,
        'admin_user_management.html',
        {'users': CustomUser.objects.order_by('username'), 'creation_form': creation_form},
    )


@login_required
@require_http_methods(['GET', 'POST'])
def password_change(request: HttpRequest) -> HttpResponse:
    if settings.GOOGLE_ONLY_SIGN_IN:
        return redirect('profile')
    setting_password = not request.user.has_usable_password()
    if setting_password and not google_recent(request):
        messages.error(request, 'Sign out and sign back in with Google before setting a password.')
        return redirect('profile')
    form_class = SetPasswordForm if setting_password else PasswordChangeForm
    form = form_class(
        user=request.user,
        data=request.POST if request.method == 'POST' else None,
    )
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-control'
    if request.method == 'POST' and form.is_valid():
        if setting_password:
            with transaction.atomic():
                current = CustomUser.objects.select_for_update().get(pk=request.user.pk)
                if not current.is_active or current.has_usable_password():
                    messages.error(request, 'Your account changed. Sign in again before changing its password.')
                    return redirect('profile')
                form.user = current
                saved_user = form.save()
        else:
            saved_user = form.save()
        update_session_auth_hash(request, saved_user)
        messages.success(request, 'Password set successfully.' if setting_password else 'Password changed successfully!')
        return redirect('profile')
    return render(request, 'change_password.html', {'form': form, 'setting_password': setting_password})


@login_required
@require_http_methods(['GET', 'POST'])
def feedback(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST':
        Feedback.objects.create(
            name=request.POST.get('name', '').strip(),
            user=request.user,
            message=request.POST.get('message', '').strip(),
            email=request.user.email,
            rating=request.POST.get('rating', 0),
        )
        return redirect('profile')
    return render(request, 'feedback_form.html')


@login_required
@require_http_methods(['GET', 'POST'])
def error_report(request: HttpRequest) -> HttpResponse:
    context = {'attachments_enabled': settings.REPORT_ATTACHMENTS_ENABLED}
    if request.method == 'POST':
        screenshot = request.FILES.get('screenshot')
        if screenshot and not settings.REPORT_ATTACHMENTS_ENABLED:
            context.update({
                'attachment_error': 'Submit this report again without a screenshot.',
                'report_name': request.POST.get('name', ''),
                'report_text': request.POST.get('error_message', ''),
            })
            return render(request, 'error_report_form.html', context, status=400)
        ErrorReport.objects.create(
            name=request.POST.get('name', '').strip(),
            user=request.user,
            email=request.user.email,
            error_message=request.POST.get('error_message', '').strip(),
            screenshot=screenshot,
        )
        return redirect('profile')
    return render(request, 'error_report_form.html', context)


@staff_member_required
def view_reports(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        'view_reports.html',
        {
            'feedbacks': Feedback.objects.order_by('-created_at'),
            'error_reports': ErrorReport.objects.order_by('-created_at'),
        },
    )

@staff_member_required
def report_screenshot(request, report_id):
    from django.http import FileResponse, Http404

    report = get_object_or_404(ErrorReport, pk=report_id)
    if not report.screenshot:
        raise Http404
    try:
        source = report.screenshot.open('rb')
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(source, as_attachment=True)
    response['Cache-Control'] = 'private, no-store'
    return response
