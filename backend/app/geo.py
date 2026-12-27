"""Approximate centre points for placing incidents on the map. Names match frontend/public/india-states.json."""

STATES = {
    "Andaman & Nicobar": (11.74, 92.66), "Andhra Pradesh": (15.9, 79.74), "Arunachal Pradesh": (28.2, 94.7),
    "Assam": (26.2, 92.9), "Bihar": (25.7, 85.5), "Chandigarh": (30.73, 76.78), "Chhattisgarh": (21.3, 81.9),
    "Dadra and Nagar Haveli and Daman and Diu": (20.3, 73.0), "Delhi": (28.65, 77.1), "Goa": (15.35, 74.05),
    "Gujarat": (22.6, 71.6), "Haryana": (29.2, 76.3), "Himachal Pradesh": (31.9, 77.2),
    "Jammu & Kashmir": (33.6, 75.0), "Jharkhand": (23.6, 85.4), "Karnataka": (14.7, 76.1), "Kerala": (10.3, 76.5),
    "Ladakh": (34.4, 77.6), "Madhya Pradesh": (23.5, 78.4), "Maharashtra": (19.5, 76.1), "Manipur": (24.7, 93.9),
    "Meghalaya": (25.5, 91.3), "Mizoram": (23.3, 92.8), "Nagaland": (26.1, 94.5), "Odisha": (20.5, 84.4),
    "Puducherry": (11.93, 79.8), "Punjab": (30.9, 75.4), "Rajasthan": (26.6, 73.8), "Sikkim": (27.55, 88.5),
    "Tamil Nadu": (11.0, 78.4), "Telangana": (17.8, 79.0), "Tripura": (23.75, 91.7), "Uttar Pradesh": (26.9, 80.8),
    "Uttarakhand": (30.1, 79.2), "West Bengal": (23.4, 87.9),
}
CITIES = {
    "ahmedabad": (23.03, 72.58), "surat": (21.17, 72.83), "vadodara": (22.31, 73.18), "gandhinagar": (23.22, 72.65),
    "rajkot": (22.3, 70.8), "mumbai": (19.2, 73.0), "pune": (18.52, 73.86), "nagpur": (21.15, 79.09),
    "bengaluru": (12.97, 77.59), "hyderabad": (17.39, 78.49), "chennai": (12.95, 80.05), "new delhi": (28.61, 77.21),
    "kolkata": (22.75, 88.3), "jaipur": (26.91, 75.79), "lucknow": (26.85, 80.95), "bhopal": (23.26, 77.41),
    "indore": (22.72, 75.86), "patna": (25.59, 85.14), "kochi": (10.05, 76.4), "guwahati": (26.14, 91.74),
    "bhubaneswar": (20.35, 85.7), "chandigarh": (30.73, 76.78),
}


# Imported research records have no place in India. They are never drawn on the map.
NOT_STATED = "Not stated"


def locate(state: str, city: str = "") -> tuple[float, float]:
    return CITIES.get(city.strip().lower()) or STATES.get(state, (0.0, 0.0))
