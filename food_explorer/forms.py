from decimal import Decimal
from urllib.parse import urlsplit
from django import forms

from .models import Rating, Restaurant
from .scoring import PRESETS


class DiscoverForm(forms.Form):
    city=forms.CharField(max_length=160,required=False)
    place=forms.CharField(max_length=15,required=False)
    q=forms.CharField(max_length=80,required=False)
    lat=forms.DecimalField(min_value=-90,max_value=90,required=False)
    lon=forms.DecimalField(min_value=-180,max_value=180,required=False)
    radius=forms.TypedChoiceField(choices=[(v,f'{v} km') for v in (1,3,5,10,20)],coerce=int,required=False)
    preset=forms.ChoiceField(choices=[(key,label) for key,(label,_) in PRESETS.items()],required=False)
    budget=forms.ChoiceField(choices=[('','Any budget'),*[(v,f'Under ₹{v}') for v in (50,100,150,200,300,500)],('custom','Custom budget')],required=False)
    custom_budget=forms.DecimalField(min_value=1,max_value=10000,required=False)
    min_hygiene=forms.TypedChoiceField(choices=[('','Any'),(50,'At least 50'),(75,'At least 75'),(90,'At least 90')],coerce=int,empty_value=None,required=False)
    quality=forms.IntegerField(min_value=0,max_value=5,required=False)
    hygiene=forms.IntegerField(min_value=0,max_value=5,required=False)
    value=forms.IntegerField(min_value=0,max_value=5,required=False)

    def clean(self):
        data=super().clean()
        if (data.get('lat') is None)!=(data.get('lon') is None):
            raise forms.ValidationError('Enter both latitude and longitude.')
        if data.get('budget')=='custom' and data.get('custom_budget') is None:
            self.add_error('custom_budget','Enter a custom budget.')
        return data


class Submission(forms.ModelForm):
    class Meta:
        model=Restaurant
        fields=('name','latitude','longitude','category','address','map_url','notes')

    def clean_map_url(self):
        value=self.cleaned_data['map_url']
        if value and urlsplit(value).scheme not in ('https','http'):
            raise forms.ValidationError('Use a web link beginning with https:// or http://.')
        return value


CHOICES=[(1,'1 · Poor'),(2,'2 · Fair'),(3,'3 · Okay'),(4,'4 · Good'),(5,'5 · Excellent')]


class Feedback(forms.ModelForm):
    quality=forms.TypedChoiceField(label='How was the food quality?',choices=CHOICES,coerce=int,widget=forms.RadioSelect)
    hygiene=forms.TypedChoiceField(label='How clean did the restaurant appear?',choices=CHOICES,coerce=int,widget=forms.RadioSelect)
    value=forms.TypedChoiceField(label='Was the food worth the price?',choices=CHOICES,coerce=int,widget=forms.RadioSelect)

    class Meta:
        model=Rating
        fields=('quality','hygiene','value','spending','dish','again')
        labels={'spending':'Approximate spending per person (INR)','again':'Would visit again'}


class DiningForm(forms.Form):
    receipt=forms.UUIDField(widget=forms.HiddenInput)
    amount=forms.DecimalField(min_value=Decimal('.01'),max_value=100000,decimal_places=2,max_digits=9)
    confirm=forms.BooleanField(label='I confirm I paid this dining expense')
