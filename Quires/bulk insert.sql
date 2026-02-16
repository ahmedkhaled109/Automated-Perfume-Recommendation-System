
BULK INSERT perfumes
FROM 'D:\Freelance\make your perfume\Data\perfumes.csv'
WITH (
    FIELDTERMINATOR = ',',
    ROWTERMINATOR = '0x0a',
    FIRSTROW = 2,
    CODEPAGE = '65001',
    DATAFILETYPE = 'char'
);

select * from perfumes

-------------------------------------------------------------------------
GO


BULK INSERT ingredients
FROM 'D:\Freelance\make your perfume\Data\ingredients.csv'
WITH (
    FIELDTERMINATOR = ',',
    ROWTERMINATOR = '0x0a',
    FIRSTROW = 2,
    CODEPAGE = '65001',
    DATAFILETYPE = 'char'
);

select * from ingredients

-----------------------------------------------------------------------------
GO


BULK INSERT perfumes_ingredients
FROM 'D:\Freelance\make your perfume\Data\perfumes_ingredients.csv'
WITH (
    FIELDTERMINATOR = ',',
    ROWTERMINATOR = '0x0a',
    FIRSTROW = 2,
    CODEPAGE = '65001',
    DATAFILETYPE = 'char'
);

select *  from perfumes_ingredients
