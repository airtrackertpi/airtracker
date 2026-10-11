"""Respuestas de ejemplo con el formato CSV de la API de área de FIRMS."""

VIIRS_HEADER = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_ti5,frp,daynight"
)

MODIS_HEADER = (
    "latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_t31,frp,daynight"
)

VIIRS_CSV = f"""{VIIRS_HEADER}
4.12345,-72.5,330.5,0.39,0.36,2025-02-10,542,N,VIIRS,n,2.0NRT,290.1,5.3,N
5.0,-71.25,345.2,0.4,0.37,2025-02-10,1805,N,VIIRS,h,2.0NRT,295.0,12.8,D
"""

MODIS_CSV = f"""{MODIS_HEADER}
6.5,-70.1,320.4,1.0,1.0,2025-02-11,0315,T,MODIS,78,6.1NRT,295.3,20.1,N
"""
