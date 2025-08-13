"""
Django forms for the scraper application.
Handles file uploads, authentication, and data validation.
"""
from django import forms
from django.core.exceptions import ValidationError
from django.conf import settings
from django.core.validators import FileExtensionValidator
import openpyxl
import xlrd
from .models import UploadExcel


class LoginForm(forms.Form):
    """Simple login form for Django authentication"""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'mt-1 block w-full px-3 py-2 bg-white border border-gray-300 rounded-md text-sm shadow-sm placeholder-gray-400 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500',
            'placeholder': 'Enter username',
            'autocomplete': 'username',
        })
    )

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'mt-1 block w-full px-3 py-2 bg-white border border-gray-300 rounded-md text-sm shadow-sm placeholder-gray-400 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500',
            'placeholder': 'Enter password',
            'autocomplete': 'current-password',
        })
    )


class ExcelUploadForm(forms.ModelForm):
    """Form for uploading Excel files with EAN codes"""

    file_path = forms.FileField(
        label='Excel File',
        help_text='Upload an Excel file (.xlsx or .xls) with EAN codes in the first column',
        validators=[FileExtensionValidator(allowed_extensions=['xlsx', 'xls'])],
        widget=forms.FileInput(attrs={
            'class': 'block w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100',
            'accept': '.xlsx,.xls',
            'id': 'excel-file-input'
        })
    )

    class Meta:
        model = UploadExcel
        fields = ['file_path']

    def clean_file_path(self):
        """Validate the uploaded Excel file"""
        file = self.cleaned_data.get('file_path')

        if not file:
            raise ValidationError('Please select a file to upload.')

        # Check file size
        if file.size > settings.FILE_UPLOAD_MAX_MEMORY_SIZE:
            max_size_mb = settings.FILE_UPLOAD_MAX_MEMORY_SIZE / (1024 * 1024)
            raise ValidationError(f'File size must be less than {max_size_mb:.1f} MB.')

        # Check file extension
        allowed_extensions = ['xlsx', 'xls']
        file_extension = file.name.split('.')[-1].lower()
        if file_extension not in allowed_extensions:
            raise ValidationError('Only Excel files (.xlsx, .xls) are allowed.')

        # Validate Excel file content
        try:
            self._validate_excel_content(file)
        except Exception as e:
            raise ValidationError(f'Invalid Excel file: {str(e)}')

        return file

    def _validate_excel_content(self, file):
        """Validate that the Excel file contains EAN codes in the first column"""
        file_extension = file.name.split('.')[-1].lower()

        try:
            if file_extension == 'xlsx':
                # For .xlsx files
                workbook = openpyxl.load_workbook(file, read_only=True)
                worksheet = workbook.active

                # Check if file has at least 2 rows (header + data)
                if worksheet.max_row < 2:
                    raise ValidationError('Excel file must contain at least one data row (excluding header).')

                # Validate EAN codes in first column (skip header row)
                ean_codes = []
                for row in range(2, min(worksheet.max_row + 1, 12)):  # Check first 10 data rows
                    cell_value = worksheet.cell(row=row, column=1).value
                    if cell_value:
                        ean_code = str(cell_value).strip()
                        if ean_code:
                            ean_codes.append(ean_code)

                workbook.close()

            else:
                # For .xls files
                workbook = xlrd.open_workbook(file_contents=file.read())
                worksheet = workbook.sheet_by_index(0)

                # Check if file has at least 2 rows
                if worksheet.nrows < 2:
                    raise ValidationError('Excel file must contain at least one data row (excluding header).')

                # Validate EAN codes in first column (skip header row)
                ean_codes = []
                for row in range(1, min(worksheet.nrows, 11)):  # Check first 10 data rows
                    cell_value = worksheet.cell_value(row, 0)
                    if cell_value:
                        ean_code = str(cell_value).strip()
                        if ean_code:
                            ean_codes.append(ean_code)

            # Reset file pointer for later use
            file.seek(0)

            # Check if we found any EAN codes
            if not ean_codes:
                raise ValidationError('No valid EAN codes found in the first column. Please ensure EAN codes start from row 2 (skip header).')

            # Basic EAN code validation (should be numeric and reasonable length)
            for ean in ean_codes[:5]:  # Check first 5 EAN codes
                if not ean.isdigit():
                    raise ValidationError(f'Invalid EAN code format: {ean}. EAN codes should contain only numbers.')
                if len(ean) < 8 or len(ean) > 14:
                    raise ValidationError(f'Invalid EAN code length: {ean}. EAN codes should be 8-14 digits long.')

        except ValidationError:
            raise
        except Exception as e:
            raise ValidationError(f'Error reading Excel file: {str(e)}. Please ensure the file is a valid Excel format.')


class FilterForm(forms.Form):
    """Form for filtering scraped results by website"""

    websites = forms.MultipleChoiceField(
        choices=[],  # Will be populated dynamically
        widget=forms.CheckboxSelectMultiple(attrs={
            'class': 'form-checkbox h-4 w-4 text-blue-600 transition duration-150 ease-in-out'
        }),
        required=False,
        label='Filter by Website'
    )

    def __init__(self, *args, **kwargs):
        available_websites = kwargs.pop('available_websites', [])
        super().__init__(*args, **kwargs)

        # Populate website choices dynamically
        self.fields['websites'].choices = [
            (website, website) for website in available_websites
        ]


class ExportForm(forms.Form):
    """Form for exporting scraped data to Excel"""

    EXPORT_FORMAT_CHOICES = [
        ('xlsx', 'Excel (.xlsx)'),
        ('csv', 'CSV (.csv)'),
    ]

    export_format = forms.ChoiceField(
        choices=EXPORT_FORMAT_CHOICES,
        initial='xlsx',
        widget=forms.RadioSelect(attrs={
            'class': 'form-radio h-4 w-4 text-blue-600 transition duration-150 ease-in-out'
        }),
        label='Export Format'
    )

    include_failed = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox h-4 w-4 text-blue-600 transition duration-150 ease-in-out'
        }),
        label='Include failed scraping attempts'
    )

    websites = forms.MultipleChoiceField(
        choices=[],  # Will be populated dynamically
        widget=forms.CheckboxSelectMultiple(attrs={
            'class': 'form-checkbox h-4 w-4 text-blue-600 transition duration-150 ease-in-out'
        }),
        required=False,
        label='Select Websites to Export (leave empty for all)'
    )

    def __init__(self, *args, **kwargs):
        available_websites = kwargs.pop('available_websites', [])
        super().__init__(*args, **kwargs)

        # Populate website choices dynamically
        self.fields['websites'].choices = [
            (website, website) for website in available_websites
        ]


# Form for manual EAN code testing (development/debugging)
class TestEANForm(forms.Form):
    """Form for testing individual EAN codes (development use)"""

    ean_code = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'mt-1 block w-full px-3 py-2 bg-white border border-gray-300 rounded-md text-sm shadow-sm placeholder-gray-400 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500',
            'placeholder': 'Enter EAN code (e.g., 3282770038545)',
        }),
        label='EAN Code'
    )

    def clean_ean_code(self):
        """Validate EAN code format"""
        ean_code = self.cleaned_data.get('ean_code', '').strip()

        if not ean_code:
            raise ValidationError('EAN code is required.')

        if not ean_code.isdigit():
            raise ValidationError('EAN code should contain only numbers.')

        if len(ean_code) < 8 or len(ean_code) > 14:
            raise ValidationError('EAN code should be 8-14 digits long.')

        return ean_code