# compassheadinglib/__init__.py
# Importing submodules to make them accessible at the package level
from .common import _Headings
from ._data import load_data as __load_data
import sys as __sys
import types as __types

__raw_compass = __load_data('compass_data.json')
__raw_wind = __load_data('pow_data.json')

#get all langs
__langs = list(__raw_compass[0]['Lang'].keys())

for __lang in __langs:
    __compass = [i['Lang'][__lang] | i for i in __raw_compass]
    __Compass = _Headings(__compass, lang=__lang)

    # Points of wind: same languages, azimuths are relative bearings from the wind
    __wind = [i['Lang'][__lang] | i for i in __raw_wind]
    __Wind = _Headings(__wind, lang=__lang, family='wind')

    __lang_ll=__lang.lower()

    # Create virtual submodule
    __module = __types.ModuleType(f'compassheadinglib.{__lang_ll}')
    __module.Compass = __Compass
    __module.Wind = __Wind
    __sys.modules[f'compassheadinglib.{__lang_ll}'] = __module

    # Make English the default at package level
    if __lang == 'EN':
        Compass=__Compass
        Wind=__Wind