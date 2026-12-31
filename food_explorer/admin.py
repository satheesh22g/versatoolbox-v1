from django.contrib import admin
from django.db import transaction
from .models import Rating, Report, Restaurant, Revision, Saved
from .scoring import invalidate


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display=('name','category','source','status','updated_at')
    list_filter=('status','source','category')
    search_fields=('name','address','external_id')
    autocomplete_fields=('merged_into',)
    actions=('approve_pending','close_listings')

    @admin.action(description='Approve selected pending listings')
    def approve_pending(self,request,queryset):
        queryset.filter(status='pending').update(status='active')

    @admin.action(description='Mark selected listings closed')
    def close_listings(self,request,queryset):
        queryset.exclude(status='merged').update(status='closed')

    def get_form(self,request,obj=None,**kwargs):
        form=super().get_form(request,obj,**kwargs)
        class MergeForm(form):
            def clean(self):
                data=super().clean()
                target=data.get('merged_into')
                if data.get('status')=='merged' and (
                    not target or target.pk==self.instance.pk or target.status!='active' or target.source!=data.get('source')
                ):
                    self.add_error('merged_into','Choose a different active identity from the same data source.')
                elif target and data.get('status')!='merged':
                    self.add_error('status','Select merged status when using a replacement identity.')
                return data
        return MergeForm

    @transaction.atomic
    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        if obj.status=='merged':
            existing=Rating.objects.filter(restaurant=obj.merged_into).values('user_id')
            Rating.objects.filter(restaurant=obj).exclude(user_id__in=existing).update(restaurant=obj.merged_into)
            saved=Saved.objects.filter(restaurant=obj.merged_into).values('user_id')
            Saved.objects.filter(restaurant=obj).exclude(user_id__in=saved).update(restaurant=obj.merged_into)
            transaction.on_commit(lambda: (invalidate(obj.pk), invalidate(obj.merged_into_id)))


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display=('restaurant','quality','hygiene','value','visible','updated_at')
    list_filter=('visible',)
    actions=('hide','restore')

    @admin.action(description='Hide selected ratings')
    def hide(self,request,queryset):
        self.set_visibility(queryset, False)

    @admin.action(description='Restore selected ratings')
    def restore(self,request,queryset):
        self.set_visibility(queryset, True)

    def set_visibility(self,queryset,visible):
        ids=list(queryset.values_list('restaurant_id',flat=True).distinct())
        queryset.update(visible=visible)
        for pk in ids:
            invalidate(pk)

    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        transaction.on_commit(lambda: invalidate(obj.restaurant_id))


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display=('restaurant','rating','resolved','created_at')
    list_filter=('resolved',)
    actions=('resolve',)

    @admin.action(description='Resolve selected reports')
    def resolve(self,request,queryset):
        queryset.update(resolved=True)


@admin.register(Revision)
class RevisionAdmin(admin.ModelAdmin):
    readonly_fields=('rating','prior','created_at')

    def has_add_permission(self,request):
        return False

    def has_delete_permission(self,request,obj=None):
        return False
