# Automated Perfume Recommendation System

## Overview

This project is an automated system that processes daily customer order files, analyzes requested ingredients, and recommends the most suitable perfume based on a calculated compatibility score.

The system integrates Python automation, SQL Server database management, and Power BI analytics to deliver an end-to-end data-driven solution.

---

## Objective

The main purpose of the system is to:

- Automatically process customer orders  
- Extract and analyze ingredient preferences  
- Match orders with available perfumes  
- Recommend the best option based on compatibility  
- Provide analytical insights through dashboards  

---

## Technologies Used

- **Python** – data processing and automation  
- **SQL Server** – database storage and management  
- **Power BI** – interactive dashboards and reporting  
- **Excel files** – input data source  

---

## System Workflow

1. **File Input**
   - Daily order files are placed in a predefined folder  
   - The system checks if the file was already processed  

2. **Data Processing**
   - Orders are read from Excel  
   - Data is cleaned and standardized  
   - Ingredients are extracted and analyzed  

3. **Ingredient Matching**
   - Exact, partial, and fuzzy matching techniques are used  
   - Orders are linked with matched ingredients  

4. **Perfume Filtering**
   - Perfumes are filtered based on occasion and gender  

5. **Score Calculation**
   - A compatibility score is calculated  
   - Perfumes are ranked by highest match  

6. **Result Storage**
   - Best recommendation is saved to the database  

7. **Archiving**
   - Processed files are archived automatically  

---

## Power BI Dashboard

The project includes an interactive dashboard with:

- KPI tracking  
- Detailed order analysis  
- Top perfumes report  
- Top customers report  
- Ingredient trend analysis  

Data can be filtered by specific date ranges and is refreshed daily.

---

## Key Benefits

- Fully automated order processing  
- Smart recommendation logic  
- Reduced manual effort  
- Accurate and consistent results  
- Actionable business insights  

---

## Author

Ahmed Khaled  
Data Analyst
